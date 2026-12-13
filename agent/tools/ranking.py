"""rank_products scores listings. recommend_outfits pairs the best ones with closet pieces.

Both are plain code on purpose: same input gives the same ranking, it's cheap,
and the evals can check it. The model's job is to explain the result, not to do the math.
"""
import re

from .. import ai
from .categories import NEEDS, guess_category, item_category, listing_category, words
from .exclusions import matches_exclusion, request_exclusions
from .memory import disliked_listing_ids
from .search import search_products, wants_single_item, wedding_guest

W_STYLE, W_PRICE, W_GAP = 0.5, 0.25, 0.25
W_REQUEST = 0.75
W_FEEDBACK = 0.3   # liked-minus-disliked similarity, so roughly +/-0.15 for a close match
RECENT_FEEDBACK = 20
SIMILAR = 0.5      # similarity at which a reason says "like something you liked"
NEUTRALS = {"black", "white", "grey", "gray", "beige", "cream", "navy", "denim", "tan", "brown", "ivory"}
MAX_OUTFITS = 3
# finishing pieces the model can ask for when they suit the occasion. never required
EXTRA_SLOTS = ("outerwear", "bag", "accessory")
# request words that say nothing about which listing fits better
FILLER_WORDS = {"the", "and", "for", "with", "under", "need", "want", "some", "something", "outfit",
                "outfits", "look", "looks", "find", "budget", "can", "you", "what", "wear", "dollars"}
# a missing piece cheaper than this is almost never the thing itself (stickers, laces,
# samples). accessories are exempt, a $3 thrifted belt is real
MIN_PIECE_PRICE = 5
# what to search for when nothing covers a slot
SLOT_QUERY = {"top": "top", "bottom": "pants", "dress": "dress", "shoes": "shoes",
              "outerwear": "light jacket", "bag": "bag", "accessory": "accessories"}


def _is_placeholder(listing):
    return listing.get("source") == "fallback_dataset"


# occasions that need dressed-up pieces around the main one. "work" is an office outfit here:
# workwear ("work boots", "work pants") is a single item and never gets pieces around it
DRESSY = re.compile(r"\b(?:work|office|business|interview|formal|meeting|professional|corporate|"
                    r"wedding|cocktail|gala|church|funeral)\b", re.IGNORECASE)
# an office outfit searches for office pieces. a wedding or gala keeps "formal shoes" (heels,
# not loafers), but both turn down sneakers and cargo pants
OFFICE = re.compile(r"\b(?:work|office|business|interview|meeting|professional|corporate)\b", re.IGNORECASE)
DRESSY_QUERY = {"shoes": "loafers", "bottom": "trousers"}
DRESSY_PLAIN = {"shoes": {"women's": "flats", "men's": "oxford shoes"}, "bottom": {}}
TOO_CASUAL = {
    "shoes": re.compile(r"\b(?:sneakers?|trainers?|running|athletic|basketball|skate|tennis|slides?|"
                        r"flip[\s-]?flops?|crocs|safety|steel[\s-]?toe|composite[\s-]?toe|work\s+boots?|"
                        r"hiking|slippers?|rain\s+boots?|esd|slip[\s-]?resistant)\b", re.IGNORECASE),
    "bottom": re.compile(r"\b(?:cargos?|carpenter|painter|ripstop|utility|joggers?|sweatpants?|"
                         r"track|leggings?|shorts|work\s+pants?|duck\s+canvas|overalls?)\b", re.IGNORECASE),
}


def dressy(ctx, occasion=""):
    """True for a work, office or formal outfit, from the request or the occasion."""
    return bool(DRESSY.search(f"{ctx.get('shopping_request') or ''} {occasion}")) or wedding_guest(ctx)


def too_casual(listing, slot, is_dressy):
    pattern = TOO_CASUAL.get(slot)
    return bool(is_dressy and pattern and pattern.search(listing.get("title") or ""))


def _search_slot(slot, ctx, price_cap=None, fit_words=frozenset(), occasion="", plain=False):
    """Look for listings for an outfit slot that neither the closet nor the earlier searches
    cover. The model searches for the main piece but rarely for the pieces around it.
    price_cap: what's left of the outfit budget after the cheapest main piece.
    fit_words: words from the request, occasion and style profile, used to pick the best match.
    occasion: searched with the slot when given ("wedding shoes"), else the user's style.
    plain: search just the item and section ("women's shoes"), for when the styled search is too noisy."""
    state = ctx["state"]
    if state.get("catalog_down"):
        return []  # each search would wait out the catalog again, and backup data can't fill a piece
    profile = state.get("style_profile") or {}
    if wedding_guest(ctx):
        occasion = "formal"  # "wedding accessories" finds ring pillows and boutonnieres
    is_dressy = dressy(ctx, occasion)
    office = bool(OFFICE.search(f"{ctx.get('shopping_request') or ''} {occasion}")) and not wedding_guest(ctx)
    section = _outfit_section(ctx)
    item = SLOT_QUERY[slot]
    if office and slot in DRESSY_QUERY:
        # "work shoes" finds safety boots and trainers: search for what's worn to the office.
        # the plain retry tries the other office shoe ("flats", "oxford shoes")
        item = (DRESSY_PLAIN[slot].get(section) if plain else None) or DRESSY_QUERY[slot]
        lead = []
    else:
        lead = [] if plain else [occasion] if occasion else (profile.get("tags") or [])[:2]
    query = " ".join(([section] if section else []) + lead + [item])
    before, source, budget = set(state["listings"]), state.get("search_source"), state.get("budget_max")
    args = {"query": query, "limit": 10}
    if price_cap is not None:
        args["budget_max"] = price_cap
    try:
        found = search_products(args, ctx)
    except Exception:
        found = {}
    # the main search's source is the one the user is told about, and a lower cap
    # for this one piece must not shrink the outfit budget
    state["search_source"], state["budget_max"] = source, budget
    keep = []
    if found.get("source") == "shopify":  # placeholder backup data never fills a piece
        keep = [l["id"] for l in found.get("listings", []) if listing_category(state["listings"].get(l["id"], l)) == slot
                and (slot == "accessory" or l["price"] >= MIN_PIECE_PRICE)
                and not too_casual(l, slot, is_dressy)]
        # the best match for the request and occasion first. among equal matches the cheaper
        # one wins, so a supporting piece isn't $175 pumps next to a $12 tee
        order = {i: n for n, i in enumerate(keep)}
        keep.sort(key=lambda i: (-len(fit_words & set(words(state["listings"][i]["title"]))),
                                 state["listings"][i]["price"], order[i]))
    for i in set(state["listings"]) - before - set(keep):
        del state["listings"][i]  # only what an outfit can use reaches the frontend
    return keep


_WOMENS = re.compile(r"\b(?:wom[ae]n'?s?|ladies|ladies'|womenswear|girls?)\b", re.IGNORECASE)
_MENS = re.compile(r"\b(?:men'?s?|mens'|menswear|boys?|gentlemen'?s?)\b", re.IGNORECASE)


def _outfit_section(ctx):
    """"women's" or "men's" for the extra-piece searches, from the main pieces found so far,
    when the form doesn't set Shop for. Without it a search for a jacket to go with a cocktail
    dress finds men's suit jackets. Mixed or unclear: None, search everything as before."""
    if (ctx.get("preferences") or {}).get("shop_for") in ("womens", "mens", "all"):
        return None  # search_products adds it, or the user wants everything
    womens = mens = 0
    for listing in ctx["state"]["listings"].values():
        title = listing.get("title") or ""
        if _WOMENS.search(title) or guess_category(title) == "dress":
            womens += 1
        elif _MENS.search(title):
            mens += 1
    if womens and not mens:
        return "women's"
    if mens and not womens:
        return "men's"
    return None


def _profile_words(profile):
    if not profile:
        return set()
    text = " ".join(profile.get("tags", []) + profile.get("colors", []))
    return set(words(text))


def _similarities(titles, references):
    """Embed both references and the candidate titles in one call."""
    texts = list(dict.fromkeys(text for text in references if text))
    if not texts:
        return {}
    try:
        vectors = ai.embed(texts + titles)
        title_vectors = vectors[len(texts):]
        if len(title_vectors) == len(titles):
            return {text: [ai.cosine(reference, vector) for vector in title_vectors]
                    for text, reference in zip(texts, vectors)}
    except Exception:
        pass  # Keep keyword scoring available when embeddings fail.
    return {}


def _style_scores(listings, profile, request, exclusions, feedback_refs=()):
    """Returns ((score, matched words) per listing, similarities by reference text).
    feedback_refs are embedded in the same call so feedback costs no extra request."""
    profile = profile or {}
    profile_words = _profile_words(profile)
    profile_text = profile.get("summary") or " ".join(sorted(profile_words))
    excluded_words = {word for attribute, _ in exclusions for word in words(attribute)}
    request_words = set(words(request)) - excluded_words
    titles = [listing["title"] for listing in listings]
    title_words = [set(words(title)) for title in titles]
    shared_words = set.intersection(*title_words)
    similarities = _similarities(titles, [profile_text, request, *feedback_refs])
    saved_matches = similarities.get(profile_text)
    request_matches = similarities.get(request)
    if saved_matches:
        low, high = min(saved_matches), max(saved_matches)
        saved_matches = [(match - low) / (high - low) if high > low else 0.5
                         for match in saved_matches]

    saved_scores, request_scores, hits = [], [], []
    for index, tokens in enumerate(title_words):
        saved_hits = profile_words & tokens
        request_hits = request_words & tokens
        saved = min(len(saved_hits) / 2, 1.0)
        current = min(len(request_hits - shared_words) / 2, 1.0)
        if saved_matches:
            saved = 0.5 * saved + 0.5 * saved_matches[index]
        if request_matches:
            current = 0.5 * current + 0.5 * max(0.0, min(1.0, request_matches[index]))
        saved_scores.append(saved)
        request_scores.append(current)
        hits.append(sorted(saved_hits | request_hits))

    # A request that matches every candidate equally leaves the saved preferences in charge.
    if len(set(request_scores)) <= 1:
        return list(zip(saved_scores, hits)), similarities
    weight = W_REQUEST if profile_text else 1
    return [(weight * current + (1 - weight) * saved, matched)
            for current, saved, matched in zip(request_scores, saved_scores, hits)], similarities


def _content_words(text):
    return {w for w in words(text) if len(w) > 2 and not w.isdigit()}


def _closest(index, title, refs, similarities):
    """How close a listing is to the nearest of refs (0..1), and which ref that is.
    Embedding similarity when available, otherwise shared words."""
    best, which = 0.0, None
    for ref in refs:
        if ref in similarities:
            score = similarities[ref][index]
        else:
            a, b = _content_words(title), _content_words(ref)
            score = len(a & b) / len(a | b) if a | b else 0.0
        if score > best:
            best, which = score, ref
    return best, which


def _feedback_refs(feedback):
    """Titles from recent thumbs up and thumbs down, newest last."""
    liked, disliked = [], []
    for entry in feedback[-RECENT_FEEDBACK:]:
        bucket = liked if entry.get("rating") == "up" else disliked
        bucket.extend(t for t in entry.get("titles") or [] if t)
    return list(dict.fromkeys(liked)), list(dict.fromkeys(disliked))


def rank_products(args, ctx):
    state = ctx["state"]
    listings = state["listings"]
    request = ctx.get("shopping_request", "")
    exclusions = request_exclusions(ctx)
    ids = [i for i in (args.get("listing_ids") or list(listings))
           if i in listings and not matches_exclusion(
               exclusions, listings[i]["title"], listing_category(listings[i]))]
    if not ids:
        state["ranked"] = []
        return {"ranked": [], "note": "no eligible listings to rank"}
    chosen = [listings[i] for i in ids]

    budget = state.get("budget_max") or max(l["price"] for l in chosen) or 1
    owned = {}
    for item in state.get("closet_items", {}).values():
        c = item_category(item)
        owned[c] = owned.get(c, 0) + 1
    disliked = disliked_listing_ids(state.get("feedback", []))
    liked_refs, disliked_refs = _feedback_refs(state.get("feedback", []))

    ranked = []
    style_scores, similarities = _style_scores(chosen, state.get("style_profile"), request, exclusions,
                                               liked_refs + disliked_refs)
    for index, (l, (style, hits)) in enumerate(zip(chosen, style_scores)):
        category = listing_category(l)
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
        # items like ones the user liked move up, like ones they disliked move down
        like, like_ref = _closest(index, l["title"], liked_refs, similarities)
        dislike, dislike_ref = _closest(index, l["title"], disliked_refs, similarities)
        score += W_FEEDBACK * (like - dislike)
        if like >= SIMILAR and like > dislike:
            reasons.append(f"similar to something they liked ({like_ref[:40]})")
        elif dislike >= SIMILAR and dislike > like:
            reasons.append(f"similar to something they disliked ({dislike_ref[:40]})")
        if l["id"] in disliked:
            score -= 0.3
            reasons.append("user disliked this one before")
        ranked.append({"id": l["id"], "score": round(score, 3), "category": category,
                       "reason": "; ".join(reasons)})

    ranked.sort(key=lambda r: -r["score"])
    state["ranked"] = ranked
    return {"ranked": ranked[:10]}


def _pick(candidates, want_words, request_words, used):
    """Choose a slot match using request, pairing, neutral, and reuse signals."""
    best, best_score = None, None
    for item in candidates:
        tags = set(words(" ".join(item.get("style_tags", [])) + " " + item.get("color", "")))
        score = (3 * len(tags & request_words) + 2 * len(tags & want_words)
                 + bool(tags & NEUTRALS) - 1.5 * used.get(item["item_id"], 0))
        if best_score is None or score > best_score:
            best, best_score = item, score
    return best


def recommend_outfits(args, ctx):
    state = ctx["state"]
    request = ctx.get("shopping_request", "")
    listing_exclusions = request_exclusions(ctx)
    listings = {i: listing for i, listing in state["listings"].items()
                if not matches_exclusion(listing_exclusions, listing["title"], listing_category(listing))}
    ranked = state.get("ranked") or [{"id": i, "category": listing_category(l)}
                                     for i, l in listings.items()]
    category_of = {r["id"]: r.get("category") for r in ranked}
    for i, listing in listings.items():
        category_of.setdefault(i, listing_category(listing))
    # a single item ("a white tee", "a fall boot") is shown on its own: no closet pieces around
    # it and nothing else bought. extras: [] alone can't say this, it also means "no extras suit"
    # the model sometimes adds extras to "find me ankle boots for fall"
    single = bool(args.get("single_item")) or wants_single_item(ctx)
    extras = [] if single else [s for s in dict.fromkeys(args.get("extras") or []) if s in EXTRA_SLOTS]
    order = [i for i in (args.get("listing_ids") or [r["id"] for r in ranked]) if i in listings]
    if extras and not args.get("listing_ids"):
        # listings found for the extras finish an outfit, they don't lead one
        order = [i for i in order if category_of.get(i) not in extras] or order
    budget = state.get("budget_max")  # what the user will spend on one whole outfit
    if budget is not None:
        order = [i for i in order if listings[i]["price"] <= budget]
    if not order:
        state["outfits"] = []
        return {"outfits": [], "note": "no eligible listings to build outfits from"}

    closet_exclusions = request_exclusions(ctx, owned=True)
    by_category = {}
    for item in state.get("closet_items", {}).values():
        category = item_category(item)
        attributes = [item.get("color", ""), *item.get("style_tags", [])]
        if not any(matches_exclusion(closet_exclusions, attribute, category) for attribute in attributes):
            by_category.setdefault(category, []).append(item)

    want = _profile_words(state.get("style_profile"))
    occasion = (args.get("occasion") or "").strip()
    excluded_words = {word for attribute, _ in closet_exclusions for word in words(attribute)}
    request_words = (set(words(request)) | set(words(occasion))) - excluded_words
    fit_words = {w for w in request_words | want if len(w) > 2 and not w.isdigit()} - FILLER_WORDS

    is_dressy = dressy(ctx, occasion)
    if is_dressy and not single:
        # cargo pants or sneakers the model's own search found don't lead a work outfit
        # when anything else can
        order = ([i for i in order if not too_casual(listings[i], category_of.get(i), True)]
                 + [i for i in order if too_casual(listings[i], category_of.get(i), True)])

    def owned(slot):
        # closet pieces for a slot that suit the occasion: the user's own sneakers don't
        # finish a cocktail or work outfit, so they don't count as having shoes either
        return [c for c in by_category.get(slot, [])
                if not too_casual({"title": f"{c.get('type', '')} {c.get('description', '')}"}, slot, is_dressy)]

    def can_fill(i, slot=None):
        # placeholder backup data can be shown when it's all there is, but never fills a piece.
        # sneakers or cargo pants don't finish a work outfit
        return (i in listings and not _is_placeholder(listings[i])
                and not too_casual(listings[i], slot, is_dressy))

    # slots the outfits need (shoes, say) or the model asked for, that nothing covers yet
    needed = [s for lid in order[:MAX_OUTFITS]
              for s in NEEDS.get(category_of.get(lid), []) if s != "outerwear"]
    ranked = list(ranked)
    price_cap = None
    if budget is not None:
        price_cap = budget - min(listings[i]["price"] for i in order[:MAX_OUTFITS])
    leads = set(order[:MAX_OUTFITS])

    def covered(slot):
        # enough real options already: not just one $130 shoe, and not a piece that leads
        # another outfit. with fewer than two the outfits come back missing pieces
        usable = [r["id"] for r in ranked if category_of.get(r["id"]) == slot and can_fill(r["id"], slot)
                  and r["id"] not in leads and (price_cap is None or listings[r["id"]]["price"] <= price_cap)]
        return len(usable) >= 2

    for slot in [] if single else dict.fromkeys(needed + extras):
        if owned(slot) or covered(slot):
            continue
        if price_cap is not None and price_cap <= 0:
            break  # the main pieces use up the whole budget
        found = _search_slot(slot, ctx, price_cap, fit_words, occasion)
        if len(found) < 2:
            # style words can swamp the item word: "minimalist neutral colors shoes" found one
            # $130 shoe among ten other things. try just the item ("women's shoes") once
            found += [i for i in _search_slot(slot, ctx, price_cap, fit_words, occasion, plain=True)
                      if i not in found]
        for i in found:
            listings[i] = state["listings"][i]
            category_of[i] = slot
            ranked.append({"id": i, "category": slot})

    # items the user turned down: never used to fill a piece. (they can still lead an
    # outfit if the model picks them, after rank_products has scored them down)
    disliked = disliked_listing_ids(state.get("feedback", []))
    outfits, used, used_listings = [], {}, set()
    for lid in order[:MAX_OUTFITS]:
        listing = listings[lid]
        # a listing whose kind the title doesn't say ("Garment dyed heavyweight" with no item
        # word) gets nothing required around it: a guess could pair a top with a top
        category = category_of.get(lid)
        closet_ids, extra_ids, missing, pieces = [], [], [], []
        pairing_words = want | set(words(listing["title"]))
        required = [] if single else [s for s in NEEDS.get(category, []) if s != "outerwear"]
        # outerwear next to a dress comes from the closet only, unless the model asked for it
        optional = ["outerwear"] if not single and "outerwear" in NEEDS.get(category, []) else []
        optional = [s for s in dict.fromkeys(optional + extras) if s != category and s not in required]

        def options_for(slot):
            # other listings for this slot, best ranked first, preferring ones that
            # aren't already in an earlier outfit
            options = [i for i in (r["id"] for r in ranked)
                       if category_of.get(i) == slot and i != lid and can_fill(i, slot) and i not in disliked]
            return ([i for i in options if i not in used_listings]
                    + [i for i in options if i in used_listings])

        # closet pieces are free, so they go first
        to_buy = []
        for slot in required + optional:
            item = _pick(owned(slot), pairing_words, request_words, used)
            if item:
                closet_ids.append(item["item_id"])
                used[item["item_id"]] = used.get(item["item_id"], 0) + 1
                pieces.append(item.get("description") or item.get("type", slot))
            elif not single and (slot in required or slot in extras):
                to_buy.append(slot)

        # then buy what's left within the budget. required pieces first, each leaving
        # enough for the cheapest option of the required pieces after it. extras only
        # get what remains, and an extra nobody can fill is skipped, not reported missing
        left = None if budget is None else budget - listing["price"]
        need = [s for s in to_buy if s in required]
        over_budget = []
        for slot in to_buy:
            options = [i for i in options_for(slot) if i not in extra_ids]
            reserve = sum(min((listings[i]["price"] for i in options_for(s)), default=0)
                          for s in need[need.index(slot) + 1:]) if slot in need else 0
            fill = next((i for i in options if left is None or listings[i]["price"] <= left - reserve), None)
            if fill:
                extra_ids.append(fill)
                if left is not None:
                    left -= listings[fill]["price"]
            elif slot in required:
                (over_budget if options else missing).append(slot)
        used_listings.update([lid, *extra_ids])

        total = round(sum(listings[i]["price"] for i in [lid, *extra_ids]), 2)
        why = listing["title"][:60]
        if pieces:
            why += " with your " + " and your ".join(pieces)
        if extra_ids:
            why += ", plus " + " and ".join(listings[i]["title"][:40] for i in extra_ids)
        if missing:
            why += f". You'd still need {' and '.join(missing)} to finish it"
        if over_budget:
            why += (f". You'd still need {' and '.join(over_budget)}; "
                    f"none found fit the rest of the ${budget:g} budget")
        # one item on its own isn't an outfit: "Option 1", and the card says so
        # just "Outfit 1": the card and the reply already say what it's for
        title = f"{'Option' if single else 'Outfit'} {len(outfits) + 1}"
        # every listing with its real price and category. pieces found here never appeared
        # in a search result the model saw, so without this it guesses prices and categories
        bought = [{"id": i, "title": listings[i]["title"][:80], "price": listings[i]["price"],
                   "category": category_of.get(i) or "other"} for i in [lid, *extra_ids]]
        outfits.append({"title": title, "closet_item_ids": closet_ids,
                        "listing_ids": [lid] + extra_ids, "listings": bought,
                        "total": total, "why": why + ".", "single": single})

    state["outfits"] = outfits
    out = {"outfits": outfits,
           "prices": "use only the prices and categories in each outfit's listings and its total"}
    if budget is not None:
        out["budget"] = f"${budget:g} for everything bought for one outfit; each total is within it"
    if any(_is_placeholder(listings[i]) for o in outfits for i in o["listing_ids"]):
        out["note"] = ("the live catalog was unavailable, so some pieces are placeholder backup data. "
                       "tell the user")
    return out
