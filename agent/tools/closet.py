"""analyze_closet labels uploaded photos. save_closet writes them to the user's closet."""
import uuid

from .. import ai, store
from .categories import CATEGORIES, guess_category

MAX_CLOSET = 10  # the proposal caps the digital closet at 10 pieces

PROMPT = """This is a photo of one clothing item from someone's closet.
Reply with JSON only:
{"is_clothing": true, false, or null when unclear,
 "category": one of %s,
 "type": "specific item type, like jeans or cardigan",
 "color": "main color",
 "style_tags": ["1 to 4 lowercase style words"],
 "description": "short description, under 12 words"}
If the photo does not show clothing, shoes, a bag, or an accessory, set is_clothing to false.
If no single item can be identified clearly, set is_clothing to null. Leave uncertain attributes
empty and don't guess a category.
Describe the item only, never the person wearing it.""" % CATEGORIES


def item_text(item):
    return " ".join([item.get("color", ""), item.get("type", ""), item.get("description", ""),
                     " ".join(item.get("style_tags", []))])


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def analyze_closet(args, ctx):
    uploads = ctx.get("uploads", {})
    items, skipped = [], []
    for image_id in (args.get("image_ids") or [])[:MAX_CLOSET]:
        image_b64 = uploads.get(image_id)
        if not image_b64:
            skipped.append({"image_id": image_id, "reason": "no uploaded photo with this id"})
            continue
        try:
            raw = ai.ask_json(PROMPT, image_b64)
        except Exception:  # one bad photo shouldn't lose the rest
            skipped.append({"image_id": image_id, "reason": "Photo analysis failed. Please re-upload this photo."})
            continue
        verdict = raw.get("is_clothing") if isinstance(raw, dict) else None
        if verdict is False:
            skipped.append({"image_id": image_id, "reason": "No garment was identified. Please retake the photo with one garment in view."})
            continue
        if verdict is not True:
            skipped.append({"image_id": image_id, "reason": "The garment wasn't clear. Please retake a clearer photo of one item."})
            continue
        garment_type = _text(raw.get("type")).lower()
        category = _text(raw.get("category")).lower()
        if category not in CATEGORIES:
            category = guess_category(garment_type)
        if not category or garment_type in {"", "item", "unknown", "unclear", "unsure", "n/a"}:
            skipped.append({"image_id": image_id, "reason": "The garment type wasn't clear. Please retake a clearer photo."})
            continue
        tags = raw.get("style_tags")
        if isinstance(tags, str):
            tags = [tags]
        if not isinstance(tags, list):
            tags = []
        clean_tags = dict.fromkeys(_text(tag).lower() for tag in tags if _text(tag))
        items.append({
            "item_id": "c" + uuid.uuid4().hex[:8],
            "image_id": image_id,
            "category": category,
            "type": garment_type,
            "color": _text(raw.get("color")).lower(),
            "style_tags": list(clean_tags)[:4],
            "description": _text(raw.get("description"))[:120],
        })
    ctx["state"]["analyzed_items"] = {i["item_id"]: i for i in items}
    photo_errors = ctx["state"].setdefault("closet_photo_errors", {})
    for item in items:
        photo_errors.pop(item["image_id"], None)
    for error in skipped:
        if error["image_id"] in uploads:
            photo_errors[error["image_id"]] = error
    out = {"items": items}
    if skipped:
        out["skipped"] = skipped
    return out


def save_closet(args, ctx):
    analyzed = ctx["state"].get("analyzed_items", {})
    ids = args.get("item_ids") or list(analyzed)
    items = [dict(analyzed[i]) for i in dict.fromkeys(ids) if i in analyzed]
    if not items:
        return {"saved": 0, "item_ids": [], "note": "nothing to save, call analyze_closet first"}

    # embeddings let retrieve_memory pull only the pieces that matter for a request
    try:
        vectors = ai.embed([item_text(i) for i in items])
    except Exception:
        vectors = [None] * len(items)  # still save, retrieval falls back to keywords
    for item, vec in zip(items, vectors):
        item["embedding"] = vec

    user_id = ctx["user_id"]
    uploads = ctx.get("uploads", {})
    saved = []
    rejected = []

    def add_items(record):
        closet = record["closet"]
        existing_ids = {item["item_id"] for item in closet}
        new_items = [item for item in items if item["item_id"] not in existing_ids]
        room = max(MAX_CLOSET - len(closet), 0)
        for item in new_items[:room]:
            image_b64 = uploads.get(item.get("image_id"))
            if image_b64:
                store.save_photo(user_id, item["item_id"], image_b64)
            closet.append(item)
            saved.append(item)
        rejected.extend(new_items[room:])

    # Check capacity and save the accepted items within the same store lock.
    store.update_user(user_id, add_items)
    for item in saved:
        ctx["state"]["closet_items"][item["item_id"]] = store.public_item(item)

    out = {"saved": len(saved), "item_ids": [item["item_id"] for item in saved]}
    if rejected:
        out["note"] = f"closet is full ({MAX_CLOSET} items max), {len(rejected)} item(s) were not saved"
    return out
