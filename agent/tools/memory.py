"""retrieve_memory loads what we know about the user. save_feedback records a
thumbs up / thumbs down so later rankings can use it."""
import time

from .. import ai, store
from .categories import words
from .closet import item_text

TOP_K = 6          # how many closet items to hand to the model
RECENT_FEEDBACK = 10


def _relevant_items(closet, query):
    """Rank closet items by embedding similarity, with a word-overlap fallback."""
    if len(closet) <= TOP_K or not query:
        return closet
    scored = None
    try:
        missing = [i for i in closet if not i.get("embedding")]
        q, *generated = ai.embed([query] + [item_text(i) for i in missing])
        fresh = {i["item_id"]: vector for i, vector in zip(missing, generated, strict=True)}
        scored = [(ai.cosine(q, fresh.get(i["item_id"], i.get("embedding"))), i) for i in closet]
    except Exception:
        scored = None
    if scored is None:
        q_words = set(words(query))
        scored = [(len(q_words & set(words(item_text(i)))), i) for i in closet]
    scored.sort(key=lambda pair: -pair[0])
    return [i for _, i in scored[:TOP_K]]


def retrieve_memory(args, ctx):
    user_id = ctx["user_id"]
    form = ctx.get("preferences") or {}  # budget / size from the form next to the chat

    def save_form(record):
        for key, value in form.items():
            if value in (None, ""):  # sent empty: the user cleared it
                record["preferences"].pop(key, None)
            else:
                record["preferences"][key] = value

    record = store.update_user(user_id, save_form) if form else store.load_user(user_id)

    state = ctx["state"]
    state["style_profile"] = state.get("style_profile") or record["style_profile"]
    # every closet item goes in state so outfits can use any of them.
    # the model only gets the most relevant few
    state["closet_items"] = {i["item_id"]: store.public_item(i) for i in record["closet"]}
    state["feedback"] = record["feedback"]

    relevant = _relevant_items(record["closet"], args.get("query", ""))
    return {
        "style_profile": state["style_profile"],
        # a saved budget is from an earlier conversation and may be stale. the
        # model shouldn't treat it as this conversation's budget, so it isn't shown
        "preferences": {k: v for k, v in record["preferences"].items() if k != "budget_max"},
        "feedback": [{k: f.get(k) for k in ("rating", "titles", "note")}
                     for f in record["feedback"][-RECENT_FEEDBACK:]],
        "closet_items": [store.public_item(i) for i in relevant],
        "closet_size": len(record["closet"]),
    }


def add_feedback(user_id, rating, listing_ids=None, titles=None, outfit_title=None, note=None):
    if rating not in ("up", "down"):
        raise ValueError("rating must be 'up' or 'down'")
    entry = {"rating": rating, "listing_ids": list(listing_ids or []), "titles": list(titles or []),
             "outfit_title": outfit_title, "note": (note or "")[:300], "at": int(time.time())}

    def change(record):
        record["feedback"].append(entry)
        del record["feedback"][:-store.MAX_FEEDBACK]

    store.update_user(user_id, change)
    return entry


def save_feedback(args, ctx):
    listings = ctx["state"].get("listings", {})
    ids = [i for i in (args.get("listing_ids") or []) if i in listings]
    try:
        add_feedback(ctx["user_id"], args.get("rating"), ids,
                     [listings[i]["title"][:80] for i in ids], args.get("outfit_title"), args.get("note"))
    except ValueError as e:
        return {"error": str(e)}
    return {"saved": True}
