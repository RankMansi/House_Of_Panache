"""Fake versions of the tools that teammates are building.

They return hard-coded data in the agreed shape so the agent loop can run end
to end today. Swap each one out in agent/tools/__init__.py when the real one is ready.
"""

_FAKE_CLOSET = [
    {"item_id": "c1", "type": "jeans", "color": "light blue", "style_tags": ["y2k", "casual"],
     "description": "light wash low-rise flare jeans"},
    {"item_id": "c2", "type": "sneakers", "color": "white", "style_tags": ["casual", "minimalist"],
     "description": "white leather sneakers"},
    {"item_id": "c3", "type": "skirt", "color": "black", "style_tags": ["minimalist"],
     "description": "black mini skirt"},
]
_saved = {}  # user_id -> list of items, stands in for the real store


def analyze_style(args, ctx):
    keywords = args.get("keywords") or ["casual"]
    profile = {
        "tags": keywords,
        "colors": ["denim blue", "white", "pink"],
        "summary": f"{', '.join(keywords)} style (stub profile)",
    }
    ctx["state"]["style_profile"] = profile
    return {"style_profile": profile}


def analyze_closet(args, ctx):
    items = [
        {"item_id": f"new-{img}", "image_id": img, "type": "top", "color": "white",
         "style_tags": ["casual"], "description": f"white top from photo {img} (stub)"}
        for img in args.get("image_ids", [])
    ]
    ctx["state"]["analyzed_items"] = {i["item_id"]: i for i in items}
    return {"items": items}


def save_closet(args, ctx):
    analyzed = ctx["state"].get("analyzed_items", {})
    ids = args.get("item_ids") or list(analyzed)
    items = [analyzed[i] for i in ids if i in analyzed]
    _saved.setdefault(ctx["user_id"], []).extend(items)
    return {"saved": len(items), "item_ids": [i["item_id"] for i in items]}


def retrieve_memory(args, ctx):
    closet = _FAKE_CLOSET + _saved.get(ctx["user_id"], [])
    profile = {"tags": ["y2k"], "colors": ["denim blue", "pink"], "summary": "y2k, playful (stub profile)"}
    state = ctx["state"]
    state["style_profile"] = state.get("style_profile") or profile
    state["closet_items"] = {i["item_id"]: i for i in closet}
    return {
        "style_profile": state["style_profile"],
        "preferences": {"budget_max": 50, "sizes": {"top": "S"}},
        "feedback": [],
        "closet_items": closet,
    }


def rank_products(args, ctx):
    listings = ctx["state"]["listings"]
    ids = [i for i in (args.get("listing_ids") or list(listings)) if i in listings]
    budget = ctx["state"].get("budget_max") or 100
    ranked = sorted(
        ({"id": i, "score": round(1 - listings[i]["price"] / (budget * 2), 2),
          "reason": "stub score, cheaper ranks higher"} for i in ids),
        key=lambda r: -r["score"],
    )
    ctx["state"]["ranked"] = ranked
    return {"ranked": ranked}


def recommend_outfits(args, ctx):
    state = ctx["state"]
    ranked_ids = [r["id"] for r in state.get("ranked", [])] or list(state["listings"])
    ids = [i for i in (args.get("listing_ids") or ranked_ids) if i in state["listings"]][:3]
    closet_ids = list(state.get("closet_items", {}))[:2]
    outfits = [
        {"title": f"Outfit {n + 1}", "closet_item_ids": closet_ids, "listing_ids": [lid],
         "why": "stub pairing"}
        for n, lid in enumerate(ids)
    ]
    state["outfits"] = outfits
    return {"outfits": outfits}
