"""rank_products scores listings. recommend_outfits pairs the best ones with closet pieces.

Both are plain code on purpose: same input gives the same ranking, it's cheap,
and the evals can check it. The model's job is to explain the result, not to do the math.
"""
from .. import ai
from .categories import NEEDS, guess_category, item_category, words

W_STYLE, W_PRICE, W_GAP = 0.5, 0.25, 0.25
NEUTRALS = {"black", "white", "grey", "gray", "beige", "cream", "navy", "denim", "tan", "brown", "ivory"}
MAX_OUTFITS = 3


def _profile_words(profile):
    if not profile:
        return set()
    text = " ".join(profile.get("tags", []) + profile.get("colors", []))
    return set(words(text))


def _style_scores(listings, profile):
    """0..1 per listing. Word overlap with the style profile, blended with embedding
    similarity when the embedding call works."""
    target = _profile_words(profile)
    overlap = []
    for l in listings:
        hits = target & set(words(l["title"]))
        overlap.append((min(len(hits) / 2, 1.0), sorted(hits)))
    if not profile or not listings:
        return overlap
    try:
        profile_text = profile.get("summary") or " ".join(profile.get("tags", []))
        vecs = ai.embed([profile_text] + [l["title"] for l in listings])
    except Exception:
        return overlap
    sims = [ai.cosine(vecs[0], v) for v in vecs[1:]]
    lo, hi = min(sims), max(sims)
    blended = []
    for (kw, hits), sim in zip(overlap, sims):
        rel = (sim - lo) / (hi - lo) if hi > lo else 0.5  # compare listings with each other
        blended.append((0.5 * kw + 0.5 * rel, hits))
    return blended


def rank_products(args, ctx):
    state = ctx["state"]
    listings = state["listings"]
    ids = [i for i in (args.get("listing_ids") or list(listings)) if i in listings]
    if not ids:
        state["ranked"] = []
        return {"ranked": [], "note": "no listings to rank, call search_products first"}
    chosen = [listings[i] for i in ids]

    budget = state.get("budget_max") or max(l["price"] for l in chosen) or 1
    owned = {}
    for item in state.get("closet_items", {}).values():
        c = item_category(item)
        owned[c] = owned.get(c, 0) + 1
    disliked = {i for f in state.get("feedback", []) if f.get("rating") == "down"
                for i in f.get("listing_ids", [])}

    ranked = []
    for l, (style, hits) in zip(chosen, _style_scores(chosen, state.get("style_profile"))):
        category = guess_category(l["title"])
        price = max(0.0, 1 - l["price"] / budget)
        have = owned.get(category, 0)
        gap = 1.0 if have == 0 else (0.5 if have == 1 else 0.0)
        if category is None:
            gap = 0.0
        score = W_STYLE * style + W_PRICE * price + W_GAP * gap
        reasons = []
        if hits:
            reasons.append("matches " + ", ".join(hits))
        reasons.append(f"${l['price']:.0f} of ${budget:.0f} budget")
        if category and have == 0:
            reasons.append(f"no {category} in the closet yet")
        if l["id"] in disliked:
            score -= 0.3
            reasons.append("user disliked this one before")
        ranked.append({"id": l["id"], "score": round(score, 3), "category": category,
                       "reason": "; ".join(reasons)})

    ranked.sort(key=lambda r: -r["score"])
    state["ranked"] = ranked
    return {"ranked": ranked[:10]}


def _pick(candidates, want_words, used):
    """Best closet item for a slot: shares style words, prefers neutrals, and we
    try not to put the same piece in every outfit."""
    best, best_score = None, None
    for item in candidates:
        tags = set(words(" ".join(item.get("style_tags", [])) + " " + item.get("color", "")))
        score = 2 * len(tags & want_words) + (1 if tags & NEUTRALS else 0) - 1.5 * used.get(item["item_id"], 0)
        if best_score is None or score > best_score:
            best, best_score = item, score
    return best


def recommend_outfits(args, ctx):
    state = ctx["state"]
    listings = state["listings"]
    ranked = state.get("ranked") or [{"id": i, "category": guess_category(l["title"])}
                                     for i, l in listings.items()]
    category_of = {r["id"]: r.get("category") for r in ranked}
    order = [i for i in (args.get("listing_ids") or [r["id"] for r in ranked]) if i in listings]
    if not order:
        state["outfits"] = []
        return {"outfits": [], "note": "no listings yet, call search_products first"}

    by_category = {}
    for item in state.get("closet_items", {}).values():
        by_category.setdefault(item_category(item), []).append(item)
    want = _profile_words(state.get("style_profile"))
    occasion = (args.get("occasion") or "").strip()

    outfits, used = [], {}
    for lid in order[:MAX_OUTFITS]:
        listing = listings[lid]
        category = category_of.get(lid) or guess_category(listing["title"]) or "accessory"
        closet_ids, extra_ids, missing, pieces = [], [], [], []
        for slot in NEEDS[category]:
            item = _pick(by_category.get(slot, []), want | set(words(listing["title"])), used)
            if item:
                closet_ids.append(item["item_id"])
                used[item["item_id"]] = used.get(item["item_id"], 0) + 1
                pieces.append(item.get("description") or item.get("type", slot))
                continue
            # nothing in the closet for this slot. try another listing we found
            fill = next((r["id"] for r in ranked if r.get("category") == slot and r["id"] != lid
                         and r["id"] in listings and r["id"] not in extra_ids), None)
            if fill and slot != "outerwear":
                extra_ids.append(fill)
            elif slot != "outerwear":  # outerwear is a nice-to-have
                missing.append(slot)

        why = listing["title"][:60]
        if pieces:
            why += " with your " + " and your ".join(pieces)
        if extra_ids:
            why += ", plus " + " and ".join(listings[i]["title"][:40] for i in extra_ids)
        if missing:
            why += f". You'd still need {' and '.join(missing)} to finish it"
        title = f"Outfit {len(outfits) + 1}" + (f" for {occasion}" if occasion else "")
        outfits.append({"title": title, "closet_item_ids": closet_ids,
                        "listing_ids": [lid] + extra_ids, "why": why + "."})

    state["outfits"] = outfits
    return {"outfits": outfits}
