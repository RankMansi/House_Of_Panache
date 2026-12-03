"""search_products: the tool the agent calls. Wraps the Shopify search with
one retry, a fallback dataset, and the budget/secondhand checks."""
import json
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


def search_products(args, ctx, _search=None):
    search = _search or shopify_search
    query = args.get("query", "")
    budget = args.get("budget_max", ctx["state"].get("budget_max"))
    form_budget = (ctx.get("preferences") or {}).get("budget_max")
    if form_budget is not None:  # the budget in the form is a hard cap, the model can't raise it
        budget = min(budget, form_budget) if budget is not None else form_budget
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
    state["budget_max"] = budget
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
    if note:
        out["note"] = note
    return out
