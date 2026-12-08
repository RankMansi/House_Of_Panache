"""HTTP API for the frontend.

  uvicorn server:app --reload --port 8000
  open http://localhost:8000/docs to try every endpoint in the browser

Set PANACHE_FAKE_LLM=1 to run with the scripted fake model (no OpenAI key needed).
"""
import base64
import binascii
import io
import json
import os
import queue
import threading
import uuid
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from PIL import Image as PILImage
from pydantic import BaseModel, Field, field_validator

from agent import ai, run_agent, store
from agent.ai import image_type
from agent.llm import DEMO_SCRIPT, FakeLLM, OpenAILLM
from agent.tools.categories import CATEGORIES
from agent.tools.closet import item_text
from agent.tools.memory import add_feedback

load_dotenv()
app = FastAPI(title="House of Panache API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

MAX_IMAGES = 10
MAX_IMAGE_B64 = 8_000_000  # about 6 MB per photo
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
IMAGE_HINT = "Use a JPEG, PNG, or WebP image. For HEIC, export it as JPEG first."


class Image(BaseModel):
    data: str                  # base64, with or without the "data:image/...;base64," prefix
    id: Optional[str] = None   # optional name so you can refer to it in the message


class ChatRequest(BaseModel):
    user_id: str
    message: str
    budget_max: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)  # 0, inf, nan: 422
    size: Optional[str] = None
    shop_for: Optional[str] = None   # "womens", "mens", or empty for all
    history: List[Dict] = Field(default_factory=list)   # earlier turns: [{"role": "user", "content": "..."}]
    images: List[Image] = Field(default_factory=list)   # moodboard screenshot or closet photos

    @field_validator("budget_max", mode="before")
    @classmethod
    def _empty_budget(cls, value):
        # an emptied number box often arrives as "" (or spaces). it means "clear the budget"
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("size", mode="before")
    @classmethod
    def _clean_size(cls, value):
        # "  " is an emptied box, same as "": it clears the saved size
        return value.strip() if isinstance(value, str) else value


    @field_validator("shop_for", mode="before")
    @classmethod
    def _clean_shop_for(cls, value):
        # anything other than the two sections means "all", which clears the saved one
        value = value.strip().lower() if isinstance(value, str) else None
        return value if value in ("womens", "mens") else None


class FeedbackRequest(BaseModel):
    user_id: str
    rating: str                                          # "up" or "down"
    listing_ids: List[str] = Field(default_factory=list)
    titles: List[str] = Field(default_factory=list)
    outfit_title: Optional[str] = None
    note: Optional[str] = None


class ItemEdit(BaseModel):
    category: Optional[str] = None
    type: Optional[str] = None
    color: Optional[str] = None
    style_tags: Optional[List[str]] = None
    description: Optional[str] = None


def make_llm():
    if os.getenv("PANACHE_FAKE_LLM") == "1":
        return FakeLLM(DEMO_SCRIPT)
    return OpenAILLM()


def _validated_image(value):
    data = value.strip()
    declared_type = None
    if data.lower().startswith("data:"):
        header, separator, data = data.partition(",")
        if not separator or not header.lower().endswith(";base64"):
            raise ValueError("Invalid image data URL. Upload the image again.")
        declared_type = header[5:-7].lower()
        if declared_type not in IMAGE_FORMATS.values():
            raise ValueError(IMAGE_HINT)
    data = "".join(data.split())
    if not data:
        raise ValueError("This image is empty. Upload it again.")
    if len(data) > MAX_IMAGE_B64:
        raise ValueError("This image is too large. Keep each photo at or below 6 MB.")
    try:
        decoded = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Invalid base64 image data. Upload the image again.") from None

    try:
        with PILImage.open(io.BytesIO(decoded), formats=tuple(IMAGE_FORMATS)) as image:
            image_format = image.format
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("This image has too many pixels. Resize it to 40 megapixels or less.")
            if getattr(image, "is_animated", False):
                raise ValueError("This image is animated. Upload a still frame instead.")
            image.verify()
        with PILImage.open(io.BytesIO(decoded), formats=(image_format,)) as image:
            image.load()
    except PILImage.DecompressionBombError:
        raise ValueError("This image has too many pixels. Resize it to 40 megapixels or less.") from None
    except (OSError, EOFError, SyntaxError):
        raise ValueError(f"This image could not be read. {IMAGE_HINT}") from None
    if declared_type and declared_type != IMAGE_FORMATS[image_format]:
        raise ValueError("The image format does not match its data URL. Upload it again in the correct format.")
    return data


def _uploads(images):
    if len(images) > MAX_IMAGES:
        raise HTTPException(400, f"at most {MAX_IMAGES} images per message")
    uploads, errors = {}, []
    for position, img in enumerate(images, start=1):
        image_id = (img.id or "").strip() or f"img{position}-{uuid.uuid4().hex[:4]}"
        try:
            if image_id in uploads:
                raise ValueError("This image ID is already in use. Give each upload a different ID.")
            uploads[image_id] = _validated_image(img.data)
        except ValueError as exc:
            errors.append({"position": position, "image_id": image_id, "reason": str(exc)})
    if errors and not uploads:
        raise HTTPException(400, {"message": "No images could be uploaded. Please re-upload the photos.",
                                  "upload_errors": errors})
    return uploads, errors


def _history(history):
    # only plain user/assistant text. the frontend can't sneak in system or tool messages
    return [{"role": m["role"], "content": str(m.get("content", ""))}
            for m in history[-20:] if m.get("role") in ("user", "assistant")]


def _prefs(req):
    """Form values for this message. A field left out keeps what's saved; a field sent
    empty (null or "") clears it."""
    prefs = {}
    for name in ("budget_max", "size", "shop_for"):
        if name in req.model_fields_set:
            value = getattr(req, name)
            prefs[name] = None if value == "" else value
    return prefs


def _run(req, uploads, upload_errors, on_progress=None):
    result = run_agent(req.message, req.user_id, make_llm(), history=_history(req.history),
                       uploads=uploads, on_progress=on_progress, preferences=_prefs(req))
    result["closet"] = _closet(req.user_id)
    if upload_errors:
        result["upload_errors"] = upload_errors
        notices = "\n".join(f"Photo {error['position']} skipped. {error['reason']}" for error in upload_errors)
        result["reply"] = notices + "\n\n" + result["reply"]
    return result


def _closet(user_id):
    items = [store.public_item(i) for i in store.load_user(user_id)["closet"]]
    for i in items:
        i["photo_url"] = (f"/closet/{user_id}/{i['item_id']}/photo"
                          if store.photo_path(user_id, i["item_id"]) else None)
    return items


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(req: ChatRequest):
    """One request, one answer. Use /chat/stream if you want the progress steps live."""
    uploads, upload_errors = _uploads(req.images)
    try:
        return _run(req, uploads, upload_errors)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"agent failed: {e}")


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """Server-sent events. Each line is `data: {json}`. You get tool_start / tool_end
    events while the agent works, then one {"type": "result", ...} with the same body
    /chat returns, or {"type": "error", "message": "..."}."""
    uploads, upload_errors = _uploads(req.images)  # validate before we start streaming
    events = queue.Queue()

    def work():
        try:
            result = _run(req, uploads, upload_errors, on_progress=events.put)
            events.put({"type": "result", **result})
        except Exception as e:
            events.put({"type": "error", "message": str(e)})
        events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while True:
            event = events.get()
            if event is None:
                break
            if event.get("type") == "done":
                continue  # the result event is the real end
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/users/{user_id}")
def get_user(user_id: str):
    """Everything we have saved about this user."""
    record = store.load_user(user_id)
    return {"style_profile": record["style_profile"], "preferences": record["preferences"],
            "feedback": record["feedback"], "closet": _closet(user_id)}


@app.delete("/users/{user_id}")
def delete_user(user_id: str):
    return {"deleted": store.delete_user(user_id)}


@app.get("/closet/{user_id}")
def get_closet(user_id: str):
    return {"items": _closet(user_id)}


@app.patch("/closet/{user_id}/{item_id}")
def edit_item(user_id: str, item_id: str, edit: ItemEdit):
    """Lets the user fix the tags the vision model gave an item."""
    changes = {k: v for k, v in edit.model_dump().items() if v is not None}
    if "category" in changes and changes["category"] not in CATEGORIES:
        raise HTTPException(400, f"category must be one of {CATEGORIES}")

    def find(record):
        return next((item for item in record["closet"] if item["item_id"] == item_id), None)

    def corrected(item):
        updated = {**item, **changes}
        if "description" not in changes and any(item.get(k) != v for k, v in changes.items()):
            updated["description"] = " ".join(
                part for part in (updated.get("color"), updated.get("type")) if part
            )
        return updated

    original = find(store.load_user(user_id))
    if original is None:
        raise HTTPException(404, "no such closet item")
    draft = corrected(original)
    text = item_text(draft)
    embedding = None
    if text.strip() and text != item_text(original):
        try:
            embedding = ai.embed([text])[0]
        except Exception:
            pass  # The correction can still be saved during an embedding outage.

    def change(record):
        item = find(record)
        if item is None:
            raise HTTPException(404, "no such closet item")
        updated = corrected(item)
        updated_text = item_text(updated)
        if updated_text != item_text(item):
            # Other fields may have changed while the embedding request was running.
            updated["embedding"] = embedding if updated_text == text else None
        item.update(updated)

    record = store.update_user(user_id, change)
    return store.public_item(find(record))


@app.delete("/closet/{user_id}/{item_id}")
def delete_item(user_id: str, item_id: str):
    if not store.delete_item(user_id, item_id):
        raise HTTPException(404, "no such closet item")
    return {"deleted": True}


@app.get("/closet/{user_id}/{item_id}/photo")
def item_photo(user_id: str, item_id: str):
    path = store.photo_path(user_id, item_id)
    if not path:
        raise HTTPException(404, "no photo for this item")
    with open(path, "rb") as f:
        head = f.read(12)
    return FileResponse(path, media_type=image_type(base64.b64encode(head).decode()))


@app.post("/feedback")
def feedback(req: FeedbackRequest):
    """Thumbs up / thumbs down on an outfit card."""
    try:
        entry = add_feedback(req.user_id, req.rating, req.listing_ids, req.titles,
                             req.outfit_title, req.note)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"saved": True, "feedback": entry}
