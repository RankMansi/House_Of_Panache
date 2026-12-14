"""search_products: the tool the agent calls. Wraps the Shopify search with
one retry, a fallback dataset, and the budget/secondhand checks."""
import json
import re
from pathlib import Path

from .categories import guess_category, is_bundle, listing_category
from .eligibility import requested_sizes, size_status, title_size, valid_merchant_url
from .exclusions import matches_exclusion, request_exclusions
from .shopify import CatalogError, shopify_search
from .sanitize import clean_title

FALLBACK_FILE = Path(__file__).resolve().parents[2] / "data" / "fallback_sample.json"


def _fallback_search(query, limit):
    items = json.loads(FALLBACK_FILE.read_text())
    words = [w for w in (query or "").lower().split() if len(w) > 2]
    hits = [i for i in items if any(w in i["title"].lower() for w in words)]
    return (hits or items)[:limit]


def _user_said(amount, ctx):
    """True if the user gave this amount as money in this conversation: "$40", "under 40",
    "40 dollars", or a plain number answering the budget question. Other numbers
    ("30th birthday", "size 10", "2 more") don't count."""
    texts = [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]
    said = {float(next(g for g in m.groups() if g)) for t in texts for m in MONEY.finditer(_clean(t))}
    if ctx.get("chat_budget") is not None:
        said.add(float(ctx["chat_budget"]))
    return float(amount) in said


# saying there's no budget, anywhere in the chat
NO_BUDGET = re.compile(
    r"\b(no|any|without a|without|flexible|open|unlimited)\s+(budget|price|price range|limit)\b"
    r"|\b(price|budget|cost)\s+(doesn'?t|does not|don'?t|do not)\s+matter\b"
    r"|\b(don'?t|do not)\s+(care|mind)\s+(about\s+)?(the\s+)?(price|cost|budget)\b")
# phrases that only mean "no budget" when they answer the budget question. on their own
# they're about something else ("the color doesn't matter", "whatever looks good")
NO_BUDGET_ANSWER = re.compile(
    r"\b(doesn'?t|does not)\s+matter\b|\bdon'?t\s+(care|mind)\b|\bnot sure\b|\bwhatever\b"
    r"|\bidk\b|\bno idea\b|\banything\b|\bnone\b")

# a follow-up asking for different items than the last answer showed: "2 more", "show me
# more", "other options", "something else", "none of these". not "more formal", "spend more",
# "use my jeans instead" or "something else to pair with it"
_NEW_THINGS = r"(options?|ones|outfits?|looks?|ideas?|choices|picks|pieces|items|suggestions)"
ASKS_FOR_NEW = re.compile(
    rf"\b(\d+|two|three|four|five|a few|a couple) more\b"
    rf"|\b(show|give|find|get) me (some )?more\b\s*(?:$|[.!?,]|please\b|{_NEW_THINGS}\b)"
    rf"|\bmore {_NEW_THINGS}\b|\bmore like (this|these|that|those)\b"
    rf"|\b(other|different|new|alternative|fresh) {_NEW_THINGS}\b|\balternatives\b"
    rf"|\b(something|anything) (else|different)\b(?!\s+(to|that|which|for|with|i|goes|go)\b)"
    rf"|\bnone of (these|those|them)\b")

_AMOUNT = r"(\d+(?:\.\d+)?)"
# a number followed by one of these counts something else: "about 3 options", "under 5 minutes"
_NOT_MONEY = (r"(?!\s*(?:%|percent|options?|outfits?|looks?|items?|pieces?|ideas?|more|minutes?|mins?"
              r"|hours?|hrs?|days?|weeks?|months?|years?|yrs?|degrees?|inch(?:es)?|in\b|cm|ft|feet|lbs?"
              r"|kg|sizes?|pairs?|colou?rs?|of\b|x\b)\b)")
MONEY = re.compile(
    rf"\$\s*{_AMOUNT}"
    rf"|\b{_AMOUNT}\s*(?:dollars|bucks|usd)\b"
    rf"|\b(?:under|below|less than|max|maximum|up to|budget(?: is| of)?|around|about|spend|"
    rf"spend about|spend around)\s+{_AMOUNT}\b{_NOT_MONEY}")
BARE_AMOUNT = re.compile(rf"^\D{{0,20}}?{_AMOUNT}\s*(?:ish)?\D{{0,20}}$")
SIZE = re.compile(r"\b(size|sz|us|uk|eu)\b")


def _clean(text):
    # "1,200" is one number, but "about 90, size 8" keeps its comma
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", (text or "").lower()).replace("’", "'")


def asks_budget(text):
    """True if an assistant message asks the user about their budget. Answers that just
    mention it ("all within your $70 budget. Want more?") don't count."""
    questions = re.findall(r"[^.!?\n]*\?", _clean(text))
    return any(re.search(r"\b(budget|spend|price range)\b", q) for q in questions)


def conversation_budget(messages):
    """The budget the user gave in this conversation, latest first, or None.

    messages: [{"role", "content"}] oldest first, ending with the current user message.
    A plain number counts when it answers the assistant asking about the budget.
    Saying the budget doesn't matter clears an earlier one."""
    budget, asked = None, False
    for m in messages:
        text = _clean(m.get("content"))
        if m.get("role") == "assistant":
            asked = asks_budget(text)
            continue
        amounts = [float(next(g for g in match.groups() if g)) for match in MONEY.finditer(text)]
        if not amounts and asked and not SIZE.search(text):
            bare = BARE_AMOUNT.match(text.strip())
            amounts = [float(bare.group(1))] if bare and _plain_amount(text, bare) else []
        if amounts:
            budget = amounts[-1]
        elif NO_BUDGET.search(text) or (asked and NO_BUDGET_ANSWER.search(text)):
            budget = None
        asked = False
    return budget


def _plain_amount(text, bare):
    """The bare number isn't followed by a count or unit word ("2 more", "3 options")."""
    return re.match(_NOT_MONEY, text[bare.end(1):]) is not None


# the user is the one getting married: then bridal listings are what they want
IS_THE_COUPLE = re.compile(
    r"\b(?:my|our) (?:own )?wedding\b|\b(?:i'?m|i am|we'?re|we are) (?:getting married|the bride|eloping)\b"
    r"|\bbridal\b|\bfor my (?:big day|ceremony)\b|\bas (?:the|a) bride\b|\bi'?m a bride\b", re.IGNORECASE)
BRIDAL = re.compile(r"\bwedding (?:dress|gown)e?s?\b|\bbridal\b|\bbride\b", re.IGNORECASE)


_WEDDING_WORDS = re.compile(r"\b(?:(?:for|to|at) (?:(?:a|the|my \w+'?s?) )?)?wedding(?:\s+guests?)?\b", re.IGNORECASE)
_JUST_A_DRESS = re.compile(r"\bdress(?:es)?\b(?!\s+(?:shirts?|shoes|pants|trousers|boots|socks))", re.IGNORECASE)
_ANY_OUTFIT = re.compile(r"^(?:(?:an?|the|some|nice|dressy|formal|outfits?|attire|looks?|clothes|something|to wear)\s*)*$",
                         re.IGNORECASE)


def guest_query(query):
    """Search words for a wedding guest. The catalog answers "wedding dress" with bridal gowns
    and "wedding guest dress" with new items only, so search by style instead:
    "wedding guest dress" -> "cocktail dress", "wedding guest outfit" -> "cocktail attire",
    "suit for a wedding" -> "suit"."""
    rest = re.sub(r"\s+", " ", _WEDDING_WORDS.sub(" ", query)).strip(" ,")
    if _ANY_OUTFIT.match(rest):
        return "cocktail attire"
    if _JUST_A_DRESS.search(rest) and not re.search(r"\b(?:cocktail|midi|maxi|mini|formal|slip|evening)\b", rest, re.I):
        return _JUST_A_DRESS.sub("cocktail dress", rest, count=1)
    return rest


def wedding_guest(ctx):
    """The chat is about going to a wedding, not getting married."""
    texts = [ctx.get("shopping_request") or "", *(ctx.get("shopping_history") or [])]
    return (any(re.search(r"\bwedding\b", t, re.IGNORECASE) for t in texts)
            and not any(IS_THE_COUPLE.search(t) for t in texts))


def budget_known(ctx):
    """The user gave a budget in this conversation (chat or form), or said there's none."""
    if ctx["state"].get("budget_max") is not None:
        return True
    texts = [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]
    return any(NO_BUDGET.search(_clean(t)) for t in texts)


def _should_ask_budget(ctx):
    """Ask once per conversation, unless the user already said there's no budget."""
    if ctx["state"].get("budget_checked") or ctx.get("asked_budget"):
        return False
    texts = [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]
    return not any(NO_BUDGET.search(_clean(t)) for t in texts)


# the user (or the model's query) already names a section: "mens jacket", "women's boots"
SAYS_SECTION = re.compile(r"\b(?:(?:wo)?men'?s?|menswear|womenswear|ladies|unisex)\b", re.I)


def _with_section(query, ctx):
    """Add the "Shop for" choice from the form ("mens" / "womens") to the search words.
    What the user types wins: if the message or the query already names a section, or
    the form says all, the query is left alone."""
    section = (ctx.get("preferences") or {}).get("shop_for")
    if section not in ("womens", "mens"):
        return query
    if SAYS_SECTION.search(f"{query} {ctx.get('shopping_request') or ''}"):
        return query
    return f"{section} {query}".strip()


# anything that asks for items, as opposed to only reacting to the last ones ("outfit 2 is too
# dressy but I love outfit 1"). generous on purpose: a false "asks" only lets a search run
ASKS_FOR_ITEMS = re.compile(
    r"\?|\b(find|show|search|look(?:ing)? for|need|want|get me|suggest|recommend|instead|swap|"
    r"replace|switch|change|try|more|less|cheaper|similar|something|anything|another|other|else)\b",
    re.IGNORECASE)


# "just the boots", "a white tee, nothing else", "solo la chaqueta"
SAYS_SINGLE = re.compile(
    r"\b(?:just|only|s[oó]lo)\s+(?:the|a|an|one|this|that|la|el|los|las|un|una)\b"
    r"|\bnothing else\b|\bjust that\b", re.IGNORECASE)
# asks for a whole outfit, or for help putting one together
SAYS_OUTFIT = re.compile(
    r"\b(?:outfits?|looks?|wear|styl(?:e|ing)|put together|head to toe|ensemble|go(?:es)? with|pair(?:ed)? with"
    r"|match(?:es)? with|complete|conjuntos?|atuendos?|look completo)\b", re.IGNORECASE)
_ITEM_CATEGORIES = {"top", "bottom", "dress", "outerwear", "shoes", "bag"}


def wants_single_item(ctx):
    """The request is for one kind of item, not an outfit: "find me ankle boots for fall",
    "just a white tee". Then nothing else is bought for it, whatever the model passed. Looks
    back through the chat for a message like "around 120" that names nothing."""
    for text in [ctx.get("shopping_request"), *reversed(ctx.get("shopping_history") or [])]:
        if not text:
            continue
        if SAYS_SINGLE.search(text):
            return True
        if SAYS_OUTFIT.search(text):
            return False
        named = _named_categories(text)
        if named:
            return len(named) == 1  # "a top with shoes" is more than one item: the model decides
    return False


def _named_categories(text):
    """The item categories a message names: "a top in size M with shoes" -> {top, shoes}."""
    found = set()
    for word in re.findall(r"[a-z]+", text.lower()):
        singular = word[:-1] if word.endswith("s") and not word.endswith("ss") else word
        category = guess_category(word) or guess_category(singular)
        if category in _ITEM_CATEGORIES:
            found.add(category)
    return found


def only_feedback(ctx):
    """Feedback was saved in this request and the message asks for nothing new."""
    return bool(ctx["state"].get("reacted_to")) and not (
        ASKS_FOR_NEW.search(_clean(ctx.get("shopping_request")))
        or ASKS_FOR_ITEMS.search(ctx.get("shopping_request") or ""))


# "work" in a request for an outfit means the office. in a catalog search it finds workwear:
# carpenter pants, safety boots, hi-vis shirts
_OFFICE_OUTFIT = re.compile(r"\b(?:for|to|at)\s+work\b|\bwork\s+(?:outfits?|looks?|clothes|wardrobe|attire|style)\b",
                            re.IGNORECASE)


def office_query(query, ctx):
    if not _OFFICE_OUTFIT.search(ctx.get("shopping_request") or "") or wants_single_item(ctx):
        return query
    return re.sub(r"\bwork\b", "office", query, flags=re.IGNORECASE)


def search_products(args, ctx, _search=None):
    search = _search or shopify_search
    if only_feedback(ctx):
        return {"error": "the user only reacted to the last outfits and didn't ask for anything new, "
                         "so don't search. say in a sentence or two what you saved, and offer to find "
                         "more like the one they liked"}
    query = _with_section(args.get("query", ""), ctx)
    guest = wedding_guest(ctx)
    guest_note = None
    if guest and guest_query(query) != query:
        guest_note = f'searched "{guest_query(query)}" instead of "{query}": the user is a wedding guest'
        query = guest_query(query)
    query = office_query(query, ctx)
    # user_budget covers one whole outfit. budget caps the price of each listing in this search
    user_budget = ctx["state"].get("budget_max")
    budget, budget_note = user_budget, None
    asked = args.get("budget_max")
    if asked is not None:
        if _user_said(asked, ctx):
            user_budget = budget = float(asked)
        elif user_budget is not None and asked <= user_budget:
            budget = float(asked)  # a lower cap for this search only
        else:  # the model makes up budgets the user never gave
            budget_note = f"ignored budget_max {asked:g}: the user didn't give that budget"
    form_budget = (ctx.get("preferences") or {}).get("budget_max")
    if form_budget is not None:  # the budget in the form is a hard cap, the model can't raise it
        budget = min(budget, form_budget) if budget is not None else form_budget
        user_budget = min(user_budget, form_budget) if user_budget is not None else form_budget
    if user_budget is None and _should_ask_budget(ctx):
        return {"error": "no budget yet. don't search: ask the user, in one short question, what "
                         "they want to spend on the whole outfit (they can say no budget), then stop",
                "ask_user": "What's your budget for this outfit?"}
    ctx["state"]["budget_checked"] = True
    limit = min(int(args.get("limit") or 10), 20)
    image_b64 = ctx.get("uploads", {}).get(args.get("image_id"))

    source, note, listings = "shopify", None, None
    for attempt in range(2):  # first try + one retry
        try:
            listings = search(query, budget_max=budget, limit=limit, image_b64=image_b64)
            ctx["state"]["catalog_down"] = False  # it's back: missing pieces can search again
            break
        except CatalogError as e:
            note = str(e)
    if listings is None:
        source = "fallback_dataset"
        ctx["state"]["catalog_down"] = True  # the missing-piece searches won't wait on it again
        listings = _fallback_search(query, limit)
        note = f"live catalog unavailable ({note}), using the backup dataset"

    # enforce the filters in code instead of trusting the search or the model
    exclusions = request_exclusions(ctx)
    target_sizes, target_category = requested_sizes(ctx, query)
    eligible = {}
    missing_link = wrong_size = 0
    for l in listings:
        if l.get("currency") != "USD":
            continue
        # malformed store data: a card needs a name and a real price
        if not str(l.get("title") or "").strip():
            continue
        if not isinstance(l.get("price"), (int, float)) or l["price"] <= 0:
            continue
        if is_bundle(l["title"]):  # "Fairycore Bundle", "Heels Mix Of 20": not one piece to wear
            continue
        if guest and BRIDAL.search(l["title"]):  # a guest shouldn't turn up in a wedding gown
            continue
        if budget is not None and l["price"] > budget:
            continue
        if "secondhand" not in l.get("condition", []):
            continue
        if not l.get("available", True):
            continue
        if exclusions and matches_exclusion(exclusions, l["title"], listing_category(l)):
            continue
        if source == "shopify" and not valid_merchant_url(l.get("url")):
            missing_link += 1
            continue
        # a card without a photo isn't worth showing: the user can't see what they'd buy.
        # (placeholder backup data has none by design and is labelled as a sample)
        if source == "shopify" and not re.match(r"https?://\S+$", str(l.get("image_url") or "").strip()):
            continue
        status = size_status(l, target_sizes, target_category,
                             womens=(ctx.get("preferences") or {}).get("shop_for") == "womens")
        if status == "mismatch":
            wrong_size += 1
            continue
        candidate = {**l, "size_status": status} if status else l
        if not candidate.get("size") and title_size(l["title"]):
            # the card shows the size the title names, not "?"
            candidate = {**candidate, "size": title_size(l["title"])}
        product_id = l.get("product_id") or l["id"]
        previous = eligible.get(product_id)
        if previous is None or (status == "match" and previous.get("size_status") != "match"):
            eligible[product_id] = candidate
    kept = list(eligible.values())

    # the size filter left too few: "70s suede jacket" found mostly mediums for a size S. search
    # once more with the size in the query ("70s suede jacket small") and add what fits
    letters = [v for system, v in target_sizes if not system and not v.replace(".", "").isdigit()]
    if (source == "shopify" and wrong_size >= 2 and len(kept) < 3 and len(letters) == 1
            and not args.get("_size_retry")):
        word = {"xs": "xs", "s": "small", "m": "medium", "l": "large"}.get(letters[0], letters[0])
        retry = search_products({**args, "query": f"{args.get('query', '')} {word}", "_size_retry": True},
                                ctx, _search)
        # the retry returns the model's short version; the full listing is in state
        full = [ctx["state"]["listings"][l["id"]] for l in retry.get("listings", []) if l["id"] in ctx["state"]["listings"]]
        have = {l.get("product_id") or l["id"] for l in kept}
        kept += [l for l in full if (l.get("product_id") or l["id"]) not in have]

    # "show me 2 more": leave out what the last answer in this conversation showed, unless
    # nothing else is left. only when the user asks for more or different things: "make it
    # cheaper" or "purple is fine after all" may want them back. a new conversation can too
    last = ctx["state"].get("last_shown") or {}
    shown = last.get("listings") or {}
    same_chat = ctx.get("shopping_history") and last.get("conversation") == ctx.get("conversation")
    if shown and same_chat and ASKS_FOR_NEW.search(_clean(ctx.get("shopping_request"))):
        fresh = [l for l in kept if l["id"] not in shown]
        if fresh and len(fresh) < len(kept):
            seen = f"left out {len(kept) - len(fresh)} listings the last answer already showed"
            note = f"{note}. {seen}" if note else seen
            kept = fresh

    state = ctx["state"]
    state["budget_max"] = user_budget
    state["search_source"] = source
    for l in kept:
        state["listings"][l["id"]] = l

    # the model only needs a short version. full data stays in state for the frontend
    short = [
        {"id": l["id"], "title": clean_title(l["title"]), "price": l["price"], "seller": l["seller"],
         **({"size": l.get("size"), "size_status": l["size_status"]} if l.get("size_status") else {})}
        for l in kept
    ]
    out = {"source": source, "count": len(short), "listings": short}
    if exclusions:
        limitation = "Exclusions use listing titles. Attributes missing from a title are unverified."
        note = f"{note}. {limitation}" if note else limitation
    if budget_note:
        note = f"{note}. {budget_note}" if note else budget_note
    if guest_note:
        note = f"{note}. {guest_note}" if note else guest_note
    if missing_link:
        reason = f"Skipped {missing_link} result(s) with unusable merchant links."
        note = f"{note} {reason}" if note else reason
    if wrong_size:
        reason = f"Skipped {wrong_size} result(s) with mismatched sizes."
        note = f"{note} {reason}" if note else reason
    if not kept and (missing_link or wrong_size):
        reason = "No eligible listings remained. Try a different search or size."
        note = f"{note} {reason}"
    if any(l.get("size_status") == "unverified" for l in kept):
        limitation = "Some sizes are unverified. Check the merchant's size details before buying."
        note = f"{note}. {limitation}" if note else limitation
    if note:
        out["note"] = note
    return out
