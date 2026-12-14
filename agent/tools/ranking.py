"""rank_products scores listings. recommend_outfits pairs the best ones with closet pieces.

Both are plain code on purpose: same input gives the same ranking, it's cheap,
and the evals can check it. The model's job is to explain the result, not to do the math.
"""
import re

from .. import ai
from .categories import NEEDS, guess_category, is_set, item_category, listing_category, words
from .exclusions import matches_exclusion, request_exclusions
from .memory import disliked_listing_ids, mentioned_outfits
from .sanitize import clean_title
from .search import (ASKS_FOR_ITEMS, ASKS_FOR_NEW, _clean, _should_ask_budget, budget_known, only_feedback, search_products, wants_single_item,
                     wedding_guest)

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
# a puffer over denim shorts and a cami is out of season: a heavy layer is only added as an
# extra when the user mentions the cold. a light jacket is fine
HEAVY_LAYER = re.compile(r"\b(?:puffer|parka|down|ski|snow|insulated|fleece|anorak|overcoat|windbreaker|"
                         r"rain\s*coat|shell)\b", re.IGNORECASE)
COLD = re.compile(r"\b(?:cold|winter|snow|freezing|ski|chilly)\b", re.IGNORECASE)
# a matching set is a top and a bottom in one: it only needs shoes
SET_NEEDS = {"set": ["shoes"]}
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
                        r"hiking|slippers?|rain\s+boots?|esd|slip[\s-]?resistant|"
                        # running shoes sold by model name: "Glycerin 23", "Ghost 16", "Revel 8"
                        r"glycerin|ghost\s*\d+|revel\s*\d+|adrenaline|clifton|bondi|pegasus|vomero|kayano|"
                        r"nimbus|gel[\s-]\w+|ultraboost|cloudmonster|novablast|wave\s+rider)\b", re.IGNORECASE),
    "bottom": re.compile(r"\b(?:cargos?|carpenter|painter|ripstop|utility|joggers?|sweatpants?|"
                         r"track|leggings?|shorts|work\s+pants?|duck\s+canvas|overalls?)\b", re.IGNORECASE),
}


# an office outfit is dressier than "not sneakers": no camis, tanks or denim shorts either
OFFICE_TOO_CASUAL = {
    "top": re.compile(r"\b(?:camisoles?|cami|tank|tanks|tube|halter|bralette|crop(?:ped)?|sequins?|sparkly|"
                      r"t[\s-]?shirts?|tees?|hoodie|sweatshirt|jersey|"
                      r"graphic|bodysuit|corset|tie[\s-]?front|backless|mesh|sheer)\b", re.IGNORECASE),
    "bottom": re.compile(r"\b(?:denim\s+(?:shorts|skirt|mini)|frayed|distressed|ripped|mini\s*skirt|micro|"
                         r"cut[\s-]?offs?|bike\s+shorts)\b", re.IGNORECASE),
}


def _asked(ctx, occasion=""):
    """The request, with the one before it when this message only changes it: "dont include
    items from my closet" after "work outfits that are office casual" is still for the office."""
    request = ctx.get("shopping_request") or ""
    history = [t for t in ctx.get("shopping_history", ()) if t and t != request]
    follow_up = history and not DRESSY.search(request) and not SAYS_NEW_OCCASION.search(request)
    return f"{request} {history[-1] if follow_up else ''} {occasion}"


# a message that starts something new doesn't carry the last one's occasion
SAYS_NEW_OCCASION = re.compile(r"\b(?:date|brunch|party|beach|vacation|holiday|concert|festival|gym|weekend|"
                               r"casual|girly|night\s+out|dinner|school|class)\b", re.IGNORECASE)


def dressy(ctx, occasion=""):
    """True for a work, office or formal outfit, from the request or the occasion."""
    return bool(DRESSY.search(_asked(ctx, occasion))) or wedding_guest(ctx)


# running shoes sold by model name ("Glycerin 23", "Ghost 16") finish a gym or athleisure
# outfit, not a y2k or girly one
RUNNING_SHOE = re.compile(r"\b(?:glycerin|ghost\s*\d+|revel\s*\d+|adrenaline|clifton|bondi|pegasus|vomero|"
                          r"kayano|nimbus|gel[\s-]\w+|ultraboost|cloudmonster|novablast|wave\s+rider|running)\b",
                          re.IGNORECASE)
SPORTY = re.compile(r"\b(?:gym|run|running|jog|workout|athleisure|athletic|sporty|sport|hike|hiking|training|"
                    r"yoga|pilates|marathon)\b", re.IGNORECASE)


def too_casual(listing, slot, is_dressy, office=False, sporty=True):
    title = listing.get("title") or ""
    if slot == "shoes" and not sporty and RUNNING_SHOE.search(title):
        return True
    pattern = TOO_CASUAL.get(slot)
    if is_dressy and pattern and pattern.search(title):
        return True
    office_pattern = OFFICE_TOO_CASUAL.get(slot)
    return bool(office and office_pattern and office_pattern.search(title))


def is_office(ctx, occasion=""):
    return bool(OFFICE.search(_asked(ctx, occasion))) and not wedding_guest(ctx)


# styles the user can ask for by name: searched with each missing piece ("y2k bag")
STYLE_WORDS = ["y2k", "90s", "80s", "70s", "60s", "00s", "2000s", "vintage", "retro", "boho", "bohemian",
               "grunge", "preppy", "minimalist", "coquette", "cottagecore", "fairycore", "streetwear", "goth",
               "gothic", "punk", "western", "coastal", "girly", "feminine", "edgy", "classic", "romantic",
               "sporty", "athleisure", "mod", "hippie", "emo", "kawaii", "balletcore", "old money", "clean girl",
               "dark academia", "indie", "skater", "rocker", "bombshell"]
_STYLE = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(STYLE_WORDS, key=len, reverse=True)) + r")\b",
                    re.IGNORECASE)


def request_style(ctx):
    """The styles named in the request (or the one it follows up), most specific first."""
    return list(dict.fromkeys(m.lower() for m in _STYLE.findall(_asked(ctx))))


def _search_slot(slot, ctx, price_cap=None, fit_words=frozenset(), occasion="", plain=False, item=None):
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
    office = is_office(ctx, occasion)
    sporty = bool(SPORTY.search(_asked(ctx, occasion)))
    section = _outfit_section(ctx)
    item = item or SLOT_QUERY[slot]
    if office and slot in DRESSY_QUERY:
        # "work shoes" finds safety boots and trainers: search for what's worn to the office.
        # the plain retry tries the other office shoe ("flats", "oxford shoes")
        item = (DRESSY_PLAIN[slot].get(section) if plain else None) or DRESSY_QUERY[slot]
        lead = []
    else:
        # the style the user asked for comes first: "y2k shoes", not "brunch shoes" (brunch
        # finds lunch bags and plain slip-ons). an occasion is used when no style was named
        style = request_style(ctx)
        lead = [] if plain else style[:1] or ([occasion] if occasion else (profile.get("tags") or [])[:2])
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
                and not too_casual(l, slot, is_dressy, office, sporty)]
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


# "girly outfits using my pieces", "style my camisole", "what goes with my jeans": the
# outfits start from the user's own pieces, and only what's missing around them is bought
_USE_MINE = re.compile(
    r"\b(?:us(?:e|ing)|with|around|style|styling|incorporat\w*|includ\w*|pair\w*|goes? with|match\w*|wear)"
    r"\s+(?:all\s+|some\s+)?(?:of\s+)?(?:my|mine)\b(?:\s+own)?(?:\s+(?P<what>[a-z'-]+))?", re.IGNORECASE)
# "pieces from my closet", "clothes I already have", "stuff in my wardrobe", "my own clothes"
_FROM_MINE = re.compile(
    r"\b(?:pieces?|items?|clothes|clothing|things|stuff)\s+(?:(?:that\s+)?i\s+(?:already\s+)?(?:have|own)"
    r"|(?:from|in|out\s+of)\s+my\s+(?:own\s+)?(?:closet|wardrobe))\b"
    r"|\b(?:from|with|using)\s+(?:what\s+i\s+(?:have|own)|my\s+(?:own\s+)?(?:closet|wardrobe))\b",
    re.IGNORECASE)
_MINE_GENERIC = {"pieces", "piece", "items", "item", "clothes", "closet", "wardrobe", "stuff", "things", "own",
                 "clothing", "outfits", "fits"}
# style words that change what the missing piece is: a girly look gets a skirt, not pants
_SOFT_STYLE = re.compile(r"\b(?:girly|feminine|cute|romantic|flirty|pretty|coquette|sweet|dainty|soft)\b",
                         re.IGNORECASE)
# a pattern on the user's piece isn't searched for in the piece around it: floral with floral clashes
_PATTERN_WORDS = {"floral", "flower", "flowers", "plaid", "striped", "stripe", "stripes", "leopard", "polka",
                  "print", "printed", "paisley", "graphic", "camo", "camouflage", "zebra", "cheetah", "snakeskin",
                  "gingham", "checkered", "tartan", "houndstooth", "patchwork", "tie-dye", "dye"}


def _patterned(text):
    return bool(set(words(text)) & _PATTERN_WORDS)


# "don't include items from my closet", "nothing from my closet", "without my clothes", "all new"
_NO_CLOSET = re.compile(
    r"\b(?:don'?t|dont|do\s+not|no|not|nothing|without|never|skip|exclude|leave\s+out|stop\s+using)\b"
    r"[^.!?]{0,30}?\b(?:my\s+(?:own\s+)?(?:closet|wardrobe|clothes|pieces|items|stuff)"
    r"|(?:items?|pieces?|clothes|things|stuff)\s+(?:from|in)\s+my)\b"
    r"|\b(?:all|only|just)\s+new\s+(?:pieces|items|clothes|stuff|things)\b", re.IGNORECASE)


def wants_no_closet(ctx):
    """The user asked for outfits without their own pieces, in this message."""
    return bool(_NO_CLOSET.search(ctx.get("shopping_request") or ""))


def reacts_only(ctx):
    """The message only reacts to the outfits shown last time ("I love outfit 1"), whether or
    not the feedback is saved yet: no new outfits are wanted."""
    request = ctx.get("shopping_request") or ""
    shown = (ctx["state"].get("last_shown") or {}).get("outfits") or []
    if only_feedback(ctx):
        return True
    return bool(mentioned_outfits(request, shown)) and not (
        ASKS_FOR_NEW.search(_clean(request)) or ASKS_FOR_ITEMS.search(request))


def wants_closet_led(ctx):
    """The user asked for outfits built from their own pieces (and may buy what's missing).
    A short follow-up ("try again", "no budget") keeps the request before it."""
    closet = ctx["state"].get("closet_items") or {}
    if not closet or wants_no_closet(ctx) or reacts_only(ctx):
        return False
    names = {w for c in closet.values() for w in words(f"{c.get('type', '')} {c.get('description', '')}")}

    def says(text):
        if _FROM_MINE.search(text or ""):
            return True
        return any((m.group("what") or "").lower() in _MINE_GENERIC | names or not m.group("what")
                   for m in _USE_MINE.finditer(text or ""))

    request = ctx.get("shopping_request") or ""
    if says(request):
        return True
    history = [t for t in ctx.get("shopping_history", ()) if t and t != request]
    return len(words(request)) <= 4 and bool(history) and says(history[-1])


def _closet_led_outfits(args, ctx):
    """Outfits that start from the user's own pieces: each closet piece is the main one, other
    closet pieces fill what they can, and the rest is searched for in the style of the piece."""
    state = ctx["state"]
    if not budget_known(ctx) and _should_ask_budget(ctx):
        return {"error": "no budget yet for the pieces to buy around their closet. ask the user, in "
                         "one short question, what they'd like to spend on one outfit"}
    request = " ".join([*ctx.get("shopping_history", ())[-1:], ctx.get("shopping_request") or ""])
    exclusions = request_exclusions(ctx, owned=True)
    leads, by_category = [], {}
    lead_dressy = dressy(ctx, args.get("occasion") or "")
    lead_office = is_office(ctx, args.get("occasion") or "")
    for item in state["closet_items"].values():
        category = item_category(item)
        attributes = [item.get("color", ""), item.get("description", ""), item.get("type", "")]
        if category not in NEEDS or any(matches_exclusion(exclusions, a, category) for a in attributes):
            continue
        # a cami or denim shorts don't start a work outfit either
        if too_casual({"title": f"{item.get('type', '')} {item.get('description', '')}"}, category,
                      lead_dressy, lead_office):
            continue
        by_category.setdefault(category, []).append(item)
        if category in ("top", "bottom", "dress", "outerwear"):
            leads.append(item)
    if not leads:
        return None
    budget = state.get("budget_max")
    soft = bool(_SOFT_STYLE.search(request))
    style = " ".join(dict.fromkeys(w.lower() for w in _SOFT_STYLE.findall(request)))
    listings = state["listings"]
    category_of = {i: listing_category(l) for i, l in listings.items()}
    is_dressy = dressy(ctx, args.get("occasion") or "")
    office = is_office(ctx, args.get("occasion") or "")
    sporty = bool(SPORTY.search(_asked(ctx, args.get("occasion") or "")))
    # each lead gets its turn, until three outfits: one piece makes three outfits around it
    turns = [leads[n % len(leads)] for n in range(min(MAX_OUTFITS, max(len(leads), MAX_OUTFITS)))]
    options, outfits, used_listings, used_owned = {}, [], set(), {}

    def options_for(slot, lead):
        # listings already found for this slot, then a search in the lead piece's style
        if slot not in options:
            lead_words = set(words(" ".join(lead.get("style_tags", [])) + " " + lead.get("color", "")))
            fit = (set(words(request)) | lead_words) - FILLER_WORDS - _PATTERN_WORDS
            # a girly look gets a skirt and ballet flats or mary janes: "girly shoes" finds charms
            soft_item = {"bottom": "skirt", "shoes": "ballet flats"} if soft and not is_dressy else {}
            item = soft_item.get(slot)
            lead_style = " ".join(t for t in lead.get("style_tags", [])[:2] if t not in _PATTERN_WORDS)
            found = [i for i in listings if category_of.get(i) == slot and not _is_placeholder(listings[i])
                     and not too_casual(listings[i], slot, is_dressy, office, sporty)]
            if len(found) < 2:
                found += _search_slot(slot, ctx, budget, fit, style or lead_style, item=item)
            if len(found) < 2:
                plain_item = "mary jane shoes" if item == "ballet flats" else item
                found += [i for i in _search_slot(slot, ctx, budget, fit, style or lead_style, plain=True,
                                                  item=plain_item) if i not in found]
            found = [i for i in dict.fromkeys(found) if i in state["listings"]]
            if _patterned(f"{lead.get('description', '')} {' '.join(lead.get('style_tags', []))}"):
                # around a patterned piece, solids first: a camo skirt under a floral top clashes
                found = ([i for i in found if not _patterned(listings[i]["title"])]
                         + [i for i in found if _patterned(listings[i]["title"])])
            for i in found:
                category_of[i] = slot
            options[slot] = found
        return options[slot]

    for lead in turns:
        category = item_category(lead)
        closet_ids, bought, missing = [lead["item_id"]], [], []
        pieces = [lead.get("description") or lead.get("type", category)]
        left = budget
        for slot in [s for s in NEEDS.get(category, []) if s != "outerwear"]:
            owned = [c for c in by_category.get(slot, []) if c["item_id"] not in closet_ids
                     and not too_casual({"title": f"{c.get('type', '')} {c.get('description', '')}"}, slot, is_dressy, office)]
            pick = _pick(owned, set(words(" ".join(lead.get("style_tags", [])))), set(words(request)), used_owned)
            if pick:
                closet_ids.append(pick["item_id"])
                used_owned[pick["item_id"]] = used_owned.get(pick["item_id"], 0) + 1
                pieces.append(pick.get("description") or pick.get("type", slot))
                continue
            choices = [i for i in options_for(slot, lead) if left is None or listings[i]["price"] <= left]
            fill = next((i for i in choices if i not in used_listings), choices[0] if choices else None)
            if fill:
                bought.append(fill)
                used_listings.add(fill)
                if left is not None:
                    left -= listings[fill]["price"]
            else:
                missing.append(slot)
        if not bought and len(closet_ids) == 1:
            continue  # nothing found around this piece: not an outfit
        why = "Your " + " with your ".join(pieces)
        if bought:
            why += ", plus " + " and ".join(listings[i]["title"][:40] for i in bought)
        if missing:
            why += f". You'd still need {' and '.join(missing)} to finish it"
        outfits.append({"title": f"Outfit {len(outfits) + 1}", "closet_item_ids": closet_ids,
                        "listing_ids": bought,
                        "listings": [{"id": i, "title": clean_title(listings[i]["title"]), "price": listings[i]["price"],
                                      "category": category_of.get(i) or "other"} for i in bought],
                        "total": round(sum(listings[i]["price"] for i in bought), 2),
                        "why": why + ".", "single": False})
    if not outfits:
        return None
    state["outfits"] = outfits
    out = {"outfits": outfits, "built_around": "the user's own closet pieces, as they asked",
           "prices": "use only the prices and categories in each outfit's listings and its total"}
    if budget is not None:
        out["budget"] = f"${budget:g} for everything bought for one outfit; each total is within it"
    return out


def recommend_outfits(args, ctx):
    state = ctx["state"]
    if not (bool(args.get("single_item")) or wants_single_item(ctx)) and wants_closet_led(ctx):
        led = _closet_led_outfits(args, ctx)
        if led is not None:
            return led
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
    if not single:
        # a matching set is a whole outfit already: single pieces lead first, so the outfits
        # are built from them and the closet, and a set only fills in when there's nothing else
        sets = [i for i in order if category_of.get(i) is None and is_set(listings[i]["title"])]
        # a listing whose kind the title doesn't say ("Womens Y2K drop") gets nothing around it
        unknown = [i for i in order if category_of.get(i) is None and i not in sets]
        order = [i for i in order if i not in sets and i not in unknown] + sets + unknown
        for i in sets:
            category_of[i] = "set"
    if not order:
        # nothing found to buy, but the user owns clothes: build around those, whatever the
        # wording was ("cute outfits from what's in there"). an outfit can always start from
        # their own piece and buy only what's missing
        # (not for a message that only reacts to the last outfits: nothing new was asked for)
        if not single and state.get("closet_items") and not wants_no_closet(ctx) and not reacts_only(ctx):
            led = _closet_led_outfits(args, ctx)
            if led is not None:
                return led
        state["outfits"] = []
        return {"outfits": [], "note": "no eligible listings to build outfits from"}

    closet_exclusions = request_exclusions(ctx, owned=True)
    by_category = {}
    # "don't include items from my closet": every piece is bought
    for item in ([] if wants_no_closet(ctx) else state.get("closet_items", {}).values()):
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
    office = is_office(ctx, occasion)
    sporty = bool(SPORTY.search(_asked(ctx, occasion)))
    if is_dressy and not single:
        # cargo pants or sneakers the model's own search found don't lead a work outfit
        # when anything else can
        order = ([i for i in order if not too_casual(listings[i], category_of.get(i), True, office)]
                 + [i for i in order if too_casual(listings[i], category_of.get(i), True, office)])

    def owned(slot):
        # closet pieces for a slot that suit the occasion: the user's own sneakers don't
        # finish a cocktail or work outfit, so they don't count as having shoes either
        return [c for c in by_category.get(slot, [])
                if not too_casual({"title": f"{c.get('type', '')} {c.get('description', '')}"}, slot, is_dressy, office)]

    def can_fill(i, slot=None):
        # placeholder backup data can be shown when it's all there is, but never fills a piece.
        # sneakers or cargo pants don't finish a work outfit
        return (i in listings and not _is_placeholder(listings[i])
                and not too_casual(listings[i], slot, is_dressy, office, sporty))

    # slots the outfits need (shoes, say) or the model asked for, that nothing covers yet
    needed = [s for lid in order[:MAX_OUTFITS]
              for s in SET_NEEDS.get(category_of.get(lid)) or NEEDS.get(category_of.get(lid), []) if s != "outerwear"]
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
        required = [] if single else [s for s in SET_NEEDS.get(category) or NEEDS.get(category, [])
                                      if s != "outerwear"]
        # outerwear next to a dress comes from the closet only, unless the model asked for it
        optional = ["outerwear"] if not single and "outerwear" in NEEDS.get(category, []) else []
        optional = [s for s in dict.fromkeys(optional + extras) if s != category and s not in required]

        def options_for(slot):
            # other listings for this slot, best ranked first, preferring ones that
            # aren't already in an earlier outfit
            options = [i for i in (r["id"] for r in ranked)
                       if category_of.get(i) == slot and i != lid and can_fill(i, slot) and i not in disliked
                       and not (slot == "outerwear" and slot not in required and HEAVY_LAYER.search(listings[i]["title"])
                                and not COLD.search(_asked(ctx, occasion)))]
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
        bought = [{"id": i, "title": clean_title(listings[i]["title"]), "price": listings[i]["price"],
                   "category": category_of.get(i) or "other"} for i in [lid, *extra_ids]]
        outfits.append({"title": title, "closet_item_ids": closet_ids,
                        "listing_ids": [lid] + extra_ids, "listings": bought,
                        "total": total, "why": why + ".", "single": single, "_lead": category})

    # the search found too few real pieces to lead three outfits (only sets, or listings whose
    # kind the title doesn't say): the user's own pieces lead the rest, with only what's missing bought
    real = [o for o in outfits if o["_lead"] not in (None, "set")]
    rest = [o for o in outfits if o not in real]
    if (not single and rest and len(real) < MAX_OUTFITS and state.get("closet_items")
            and not wants_no_closet(ctx) and not state.get("catalog_down")):
        led = _closet_led_outfits(args, ctx) or {}
        state["outfits"] = outfits  # _closet_led_outfits replaced it; the final list is set below
        shown = {(frozenset(o["closet_item_ids"]), frozenset(o["listing_ids"])) for o in real}
        own = [o for o in led.get("outfits", []) if (o["listing_ids"] or len(o["closet_item_ids"]) > 1)
               and (frozenset(o["closet_item_ids"]), frozenset(o["listing_ids"])) not in shown]
        # keep at least one of the model's own picks: the set or piece it chose still gets shown
        own = own[:max(0, MAX_OUTFITS - len(real) - 1)]
        outfits = (real + own + rest)[:MAX_OUTFITS]
        for n, o in enumerate(outfits, 1):
            o["title"] = f"Outfit {n}"
    for o in outfits:
        o.pop("_lead", None)

    state["outfits"] = outfits
    out = {"outfits": outfits,
           "prices": "use only the prices and categories in each outfit's listings and its total"}
    if budget is not None:
        out["budget"] = f"${budget:g} for everything bought for one outfit; each total is within it"
    if any(_is_placeholder(listings[i]) for o in outfits for i in o["listing_ids"]):
        out["note"] = ("the live catalog was unavailable, so some pieces are placeholder backup data. "
                       "tell the user")
    return out
