"""HTTP API for the frontend.

  uvicorn server:app --reload --port 8000
  open http://localhost:8000/docs to try every endpoint in the browser

Set PANACHE_FAKE_LLM=1 to run with the scripted fake model (no OpenAI key needed).
"""
import json
import os
import queue
import threading
import uuid
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import run_agent
from agent.llm import DEMO_SCRIPT, FakeLLM, OpenAILLM

load_dotenv()
app = FastAPI(title="House of Panache API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

MAX_IMAGES = 10
MAX_IMAGE_B64 = 8_000_000  # about 6 MB per photo


class Image(BaseModel):
    data: str                  # base64, with or without the "data:image/...;base64," prefix
    id: Optional[str] = None   # optional name so you can refer to it in the message


class ChatRequest(BaseModel):
    user_id: str
    message: str
    budget_max: Optional[float] = None
    size: Optional[str] = None
    history: List[Dict] = Field(default_factory=list)   # earlier turns: [{"role": "user", "content": "..."}]
    images: List[Image] = Field(default_factory=list)   # moodboard screenshot or closet photos


def make_llm():
    if os.getenv("PANACHE_FAKE_LLM") == "1":
        return FakeLLM(DEMO_SCRIPT)
    return OpenAILLM()


def _uploads(images):
    if len(images) > MAX_IMAGES:
        raise HTTPException(400, f"at most {MAX_IMAGES} images per message")
    uploads = {}
    for n, img in enumerate(images):
        data = img.data.split(",", 1)[1] if img.data.startswith("data:") else img.data
        if len(data) > MAX_IMAGE_B64:
            raise HTTPException(400, "image too large, keep each photo under about 6 MB")
        uploads[img.id or f"img{n + 1}-{uuid.uuid4().hex[:4]}"] = data
    return uploads


def _history(history):
    # only plain user/assistant text. the frontend can't sneak in system or tool messages
    return [{"role": m["role"], "content": str(m.get("content", ""))}
            for m in history[-20:] if m.get("role") in ("user", "assistant")]


def _run(req, on_progress=None):
    uploads = _uploads(req.images)  # check the photos before anything else
    prefs = {"budget_max": req.budget_max, "size": req.size}
    return run_agent(req.message, req.user_id, make_llm(), history=_history(req.history),
                     uploads=uploads, on_progress=on_progress, preferences=prefs)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(req: ChatRequest):
    """One request, one answer. Use /chat/stream if you want the progress steps live."""
    try:
        result = _run(req)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"agent failed: {e}")
    return result


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """Server-sent events. Each line is `data: {json}`. You get tool_start / tool_end
    events while the agent works, then one {"type": "result", ...} with the same body
    /chat returns, or {"type": "error", "message": "..."}."""
    uploads = _uploads(req.images)  # validate before we start streaming
    events = queue.Queue()

    def work():
        try:
            prefs = {"budget_max": req.budget_max, "size": req.size}
            result = run_agent(req.message, req.user_id, make_llm(), history=_history(req.history),
                               uploads=uploads, on_progress=events.put, preferences=prefs)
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


# closet, feedback and user-data endpoints get added once storage is in
