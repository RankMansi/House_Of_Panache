"""analyze_closet labels uploaded photos. save_closet writes them to the user's closet."""
import uuid

from .. import ai, store
from .categories import CATEGORIES, guess_category

MAX_CLOSET = 10  # the proposal caps the digital closet at 10 pieces

PROMPT = """This is a photo of one clothing item from someone's closet.
Reply with JSON only:
{"is_clothing": true or false,
 "category": one of %s,
 "type": "specific item type, like jeans or cardigan",
 "color": "main color",
 "style_tags": ["1 to 4 lowercase style words"],
 "description": "short description, under 12 words"}
If the photo does not show clothing, shoes, a bag, or an accessory, set is_clothing to false.
Describe the item only, never the person wearing it.""" % CATEGORIES


def item_text(item):
    return " ".join([item.get("color", ""), item.get("type", ""), item.get("description", ""),
                     " ".join(item.get("style_tags", []))])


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
        except Exception as e:  # one bad photo shouldn't lose the rest
            skipped.append({"image_id": image_id, "reason": f"could not read photo: {e}"})
            continue
        if not raw.get("is_clothing", True):
            skipped.append({"image_id": image_id, "reason": "doesn't look like a clothing item"})
            continue
        category = raw.get("category")
        if category not in CATEGORIES:
            category = guess_category(str(raw.get("type", ""))) or "accessory"
        items.append({
            "item_id": "c" + uuid.uuid4().hex[:8],
            "image_id": image_id,
            "category": category,
            "type": str(raw.get("type", "item")).lower(),
            "color": str(raw.get("color", "")).lower(),
            "style_tags": [str(t).lower() for t in raw.get("style_tags", [])][:4],
            "description": str(raw.get("description", ""))[:120],
        })
    ctx["state"]["analyzed_items"] = {i["item_id"]: i for i in items}
    out = {"items": items}
    if skipped:
        out["skipped"] = skipped
    return out


def save_closet(args, ctx):
    analyzed = ctx["state"].get("analyzed_items", {})
    ids = args.get("item_ids") or list(analyzed)
    items = [dict(analyzed[i]) for i in ids if i in analyzed]
    if not items:
        return {"saved": 0, "item_ids": [], "note": "nothing to save, call analyze_closet first"}

    room = MAX_CLOSET - len(store.load_user(ctx["user_id"])["closet"])
    keep, over = items[:max(room, 0)], items[max(room, 0):]

    # embeddings let retrieve_memory pull only the pieces that matter for a request
    try:
        vectors = ai.embed([item_text(i) for i in keep]) if keep else []
    except Exception:
        vectors = [None] * len(keep)  # still save, retrieval falls back to keywords
    for item, vec in zip(keep, vectors):
        item["embedding"] = vec
        image_b64 = ctx.get("uploads", {}).get(item.get("image_id"))
        if image_b64:
            store.save_photo(ctx["user_id"], item["item_id"], image_b64)

    store.update_user(ctx["user_id"], lambda r: r["closet"].extend(keep))
    for item in keep:
        ctx["state"]["closet_items"][item["item_id"]] = store.public_item(item)

    out = {"saved": len(keep), "item_ids": [i["item_id"] for i in keep]}
    if over:
        out["note"] = f"closet is full ({MAX_CLOSET} items max), {len(over)} item(s) were not saved"
    return out
