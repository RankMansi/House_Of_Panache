"""search_products: the tool the agent calls. Wraps the Shopify search with
one retry, a fallback dataset, and the budget/secondhand checks."""
import json
import re
from pathlib import Path

from .categories import guess_category
from .exclusions import matches_exclusion, request_exclusions
from .shopify import CatalogError, shopify_search

FALLBACK_FILE = Path(__file__).resolve().parents[2] / "data" / "fallback_sample.json"


def _fallback_search(query, limit):
    items = json.loads(FALLBACK_FILE.read_text())
    words = [w for w in (query or "").lower().split() if len(w) > 2]
    hits = [i for i in items if any(w in i["title"].lower() for w in words)]
    return (hits or items)[:limit]


def _user_said(amount, ctx):
    """True if the number appears in something the user wrote in this conversation."""
    texts = [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]
    said = {float(n.replace(",", "")) for t in texts for n in re.findall(r"\d[\d,]*(?:\.\d+)?", t or "")}
    return float(amount) in said


NO_BUDGET = re.compile(
    r"\b(no|any|without a|without|flexible|open|unlimited)\s+(budget|price|price range|limit)\b"
    r"|\b(price|budget|cost)\s+(doesn'?t|does not|don'?t|do not)\s+matter\b"
    r"|\b(doesn'?t|does not)\s+matter\b|\bdon'?t\s+(care|mind)\b|\bnot sure\b|\bwhatever\b")


_AMOUNT = r"(\d+(?:\.\d+)?)"
MONEY = re.compile(
    rf"\$\s*{_AMOUNT}"
    rf"|\b{_AMOUNT}\s*(?:dollars|bucks|usd)\b"
    rf"|\b(?:under|below|less than|max|maximum|up to|budget(?: is| of)?|around|about|spend|"
    rf"spend about|spend around)\s+{_AMOUNT}\b")
BARE_AMOUNT = re.compile(rf"^\D{{0,20}}?{_AMOUNT}\s*(?:ish)?\D{{0,20}}$")


def conversation_budget(messages):
    """The budget the user gave in this conversation, latest first, or None.

    messages: [{"role", "content"}] oldest first, ending with the current user message.
    A plain number counts when it answers the assistant asking about the budget.
    Saying the budget doesn't matter clears an earlier one."""
    budget, asked = None, False
    for m in messages:
        text = (m.get("content") or "").lower().replace(",", "").replace("’", "'")
        if m.get("role") == "assistant":
            asked = "budget" in text
            continue
        amounts = [float(next(g for g in match.groups() if g)) for match in MONEY.finditer(text)]
        if not amounts and asked:
            bare = BARE_AMOUNT.match(text.strip())
            amounts = [float(bare.group(1))] if bare else []
        if amounts:
            budget = amounts[-1]
        elif NO_BUDGET.search(text):
            budget = None
        asked = False
    return budget


def _should_ask_budget(ctx):
    """Ask once per conversation, unless the user already said budget doesn't matter."""
    if ctx["state"].get("budget_checked") or ctx.get("asked_budget"):
        return False
    texts = [*ctx.get("shopping_history", ()), ctx.get("shopping_request", "")]
    return not any(NO_BUDGET.search((t or "").lower().replace("’", "'")) for t in texts)


def search_products(args, ctx, _search=None):
    search = _search or shopify_search
    query = args.get("query", "")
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
            break
        except CatalogError as e:
            note = str(e)
    if listings is None:
        source = "fallback_dataset"
        listings = _fallback_search(query, limit)
        note = f"live catalog unavailable ({note}), using the backup dataset"

    # enforce the filters in code instead of trusting the search or the model
    exclusions = request_exclusions(ctx)
    kept = []
    for l in listings:
        if budget is not None and l["price"] > budget:
            continue
        if "secondhand" not in l.get("condition", []):
            continue
        if not l.get("available", True):
            continue
        if exclusions and matches_exclusion(exclusions, l["title"], guess_category(l["title"])):
            continue
        kept.append(l)

    state = ctx["state"]
    state["budget_max"] = user_budget
    state["search_source"] = source
    for l in kept:
        state["listings"][l["id"]] = l

    # the model only needs a short version. full data stays in state for the frontend
    short = [
        {"id": l["id"], "title": l["title"][:80], "price": l["price"], "seller": l["seller"]}
        for l in kept
    ]
    out = {"source": source, "count": len(short), "listings": short}
    if exclusions:
        limitation = "Exclusions use listing titles. Attributes missing from a title are unverified."
        note = f"{note}. {limitation}" if note else limitation
    if budget_note:
        note = f"{note}. {budget_note}" if note else budget_note
    if note:
        out["note"] = note
    return out
