"""retrieve_memory loads what we know about the user. save_feedback records a
thumbs up / thumbs down so later rankings can use it."""
import re
import time

from .. import ai, store
from .categories import words
from .closet import item_text
from .sanitize import clean_title

TOP_K = 6          # how many closet items to hand to the model
RECENT_FEEDBACK = 10
DUPLICATE_WINDOW = 120  # seconds. a second reaction this soon may repeat the first


def disliked_listing_ids(feedback):
    """Listings the user turned down more often than they liked them. A tee that was in
    both a liked and a disliked outfit isn't counted as disliked."""
    net = {}
    for entry in feedback:
        step = 1 if entry.get("rating") == "up" else -1
        for i in set(entry.get("listing_ids") or []):
            net[i] = net.get(i, 0) + step
    return {i for i, n in net.items() if n < 0}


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
            if isinstance(value, str):
                value = value.strip()
            if value in (None, ""):  # sent empty (or only spaces): the user cleared it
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
    state["last_shown"] = record.get("last_shown")

    relevant = _relevant_items(record["closet"], args.get("query", ""))
    out = {
        "style_profile": state["style_profile"],
        # a saved budget is from an earlier conversation and may be stale, so it isn't
        # shown. a budget this message's form sent is this conversation's, so it is
        "preferences": {k: v for k, v in record["preferences"].items()
                        if k != "budget_max" or form.get("budget_max") is not None},
        "feedback": [{k: f.get(k) for k in ("rating", "titles", "note")}
                     for f in record["feedback"][-RECENT_FEEDBACK:]],
        "closet_items": [store.public_item(i) for i in relevant],
        "closet_size": len(record["closet"]),
        # what the whole closet has, not just the items above, so "no tops" is never a guess
        "closet_categories": {c: sum(1 for i in record["closet"] if i.get("category") == c)
                              for c in sorted({i.get("category") or "other" for i in record["closet"]})},
    }
    shown = state["last_shown"]
    if shown:  # so the model can pass these titles or ids to save_feedback
        out["last_shown_outfits"] = [
            {"title": o["title"],
             "listings": [{"id": i, "title": clean_title(shown["listings"][i]["title"])}
                          for i in o["listing_ids"] if i in shown["listings"]],
             "closet_item_ids": o.get("closet_item_ids") or []}
            for o in shown["outfits"]]
    return out


def add_feedback(user_id, rating, listing_ids=None, titles=None, outfit_title=None, note=None,
                 closet_item_ids=None):
    return _save_entry(user_id, rating, listing_ids, titles, outfit_title, note, closet_item_ids)[0]


def _is_repeat(latest, entry):
    """The same reaction to the same items again within a couple of minutes, adding nothing:
    a double click, or the card's thumb plus the same thing said in the chat. A reaction to
    other items, a different note, or a note-only entry after one about items is new."""
    if latest is None or latest.get("rating") != entry["rating"]:
        return False
    if entry["at"] - latest.get("at", 0) > DUPLICATE_WINDOW:
        return False
    same_items = (set(latest.get("listing_ids") or []) == set(entry["listing_ids"])
                  and set(latest.get("titles") or []) == set(entry["titles"]))
    if not same_items:
        return False
    # no note, the same note, or a note the latest lacked (it's added there): nothing new
    return not entry["note"] or entry["note"] == latest.get("note") or not latest.get("note")


def _save_entry(user_id, rating, listing_ids=None, titles=None, outfit_title=None, note=None,
                closet_item_ids=None):
    """Returns (the saved entry, whether it's new). A repeat of the latest entry isn't saved
    again: its note, if the latest entry had none, goes on that entry."""
    if rating not in ("up", "down"):
        raise ValueError("rating must be 'up' or 'down'")
    note = (note or "").strip()[:300]
    if not (listing_ids or titles or note):
        raise ValueError("nothing to save: give listing_ids, titles or a note")
    entry = {"rating": rating, "listing_ids": list(listing_ids or []), "titles": list(titles or []),
             "outfit_title": outfit_title, "note": note, "at": int(time.time())}
    if closet_item_ids:
        entry["closet_item_ids"] = list(closet_item_ids)
    result = [entry, True]

    def change(record):
        latest = record["feedback"][-1] if record["feedback"] else None
        earlier = latest if _is_repeat(latest, entry) else None
        if earlier is not None:
            if note and not earlier.get("note"):
                earlier["note"] = note
            result[:] = [earlier, False]
            return
        record["feedback"].append(entry)
        del record["feedback"][:-store.MAX_FEEDBACK]

    store.update_user(user_id, change)
    return tuple(result)


def _find_outfit(title, outfits):
    """Match "Outfit 2", "outfit 2 for brunch" or "option 2" to a shown outfit (single items
    are titled "Option 2"): exact title first, then by number."""
    if not title:
        return None
    wanted = title.strip().lower()
    exact = next((o for o in outfits if (o.get("title") or "").lower() == wanted), None)
    number = re.search(r"\d+", wanted)
    if exact or not number:
        return exact
    return next((o for o in outfits
                 if re.match(rf"(?:outfit|option) {number.group(0)}\b", (o.get("title") or "").lower())), None)


# the outfits a message talks about: "outfit 2", "outfit #1", "the first one", "second look"
_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}
_OUTFIT_REF = re.compile(r"\b(?:outfit|look|option)\s*#?\s*(\d+)\b"
                         r"|\b(first|second|third|fourth|last)\s+(?:one|outfit|look|option)\b", re.IGNORECASE)


# "I love all three!", "both are great", "hate them all", "none of them"
_ALL_OUTFITS = re.compile(r"\b(?:all|each)\s+(?:three|two|3|2|of\s+(?:them|these|those|the\s+\w+)|outfits|looks|options)\b"
                          r"|\b(?:them|these|those)\s+all\b|\bboth\b|\bevery\s+(?:one|outfit|look|option)\b"
                          r"|\bnone\s+of\s+(?:them|these|those|the\s+\w+)\b", re.IGNORECASE)


def mentioned_outfits(text, outfits):
    """Titles of the shown outfits the message refers to, in order."""
    if _ALL_OUTFITS.search(text or ""):
        return [o["title"] for o in outfits if o.get("title")]
    found = []
    for number, ordinal in _OUTFIT_REF.findall(text or ""):
        n = int(number) if number else _ORDINALS[ordinal.lower()]
        if n == -1:
            n = len(outfits)
        outfit = _find_outfit(f"outfit {n}", outfits)
        if outfit and outfit["title"] not in found:
            found.append(outfit["title"])
    return found


def save_feedback(args, ctx):
    """Feedback can be about this answer or the previous one: each message is a new
    request, so items shown last time come from last_shown."""
    state = ctx["state"]
    shown = state.get("last_shown") or {}
    listings = {**shown.get("listings", {}), **state.get("listings", {})}
    outfit = (_find_outfit(args.get("outfit_title"), shown.get("outfits", []))
              or _find_outfit(args.get("outfit_title"), state.get("outfits", [])))
    ids = [i for i in (args.get("listing_ids") or []) if i in listings]
    if not ids and outfit:
        ids = [i for i in outfit["listing_ids"] if i in listings]
    if args.get("rating") not in ("up", "down"):
        return {"error": "rating must be 'up' or 'down'"}
    if not ids and not (args.get("note") or "").strip():
        return {"saved": False, "items": [],
                "note": "couldn't tell which items this is about, so nothing was saved. pass an "
                        "outfit_title or listing_ids from last_shown_outfits"}
    try:
        entry, new = _save_entry(ctx["user_id"], args.get("rating"), ids,
                                 [listings[i]["title"][:80] for i in ids], args.get("outfit_title"),
                                 args.get("note"), closet_item_ids=(outfit or {}).get("closet_item_ids"))
    except ValueError as e:
        return {"error": str(e)}
    if outfit:
        state.setdefault("reacted_to", []).append(outfit["title"])
    if not new:
        out = {"saved": True, "items": entry.get("titles") or [],
               "note": "already saved a moment ago, not saved twice"}
    else:
        # rankings later in this same request use it too ("not outfit 1, show me others")
        state.setdefault("feedback", []).append(entry)
        out = {"saved": True, "items": [listings[i]["title"][:80] for i in ids]}
        if not ids:
            out["note"] = ("couldn't tell which items this is about, so only the note was saved. "
                           "pass an outfit_title or listing_ids from last_shown_outfits")
    # the model tends to save the first reaction and move on. point out the others
    left = [t for t in mentioned_outfits(ctx.get("shopping_request"), shown.get("outfits", []))
            if t not in state.get("reacted_to", [])]
    if left:
        out["still_to_save"] = left
        out["next"] = (f"the user's message also reacts to {', '.join(left)}. call save_feedback "
                       "for each of them too, with the rating that matches what they said")
    return out
