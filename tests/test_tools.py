from agent.loop import new_state
from agent.tools.categories import guess_category
from agent.tools.ranking import rank_products, recommend_outfits


def ctx():
    return {"user_id": "u1", "uploads": {}, "state": new_state(), "preferences": {}}


def listing(i, title, price):
    return {"id": i, "title": title, "price": price, "currency": "USD", "image_url": None,
            "url": f"https://example.com/{i}", "seller": "shop", "condition": ["secondhand"],
            "available": True, "source": "shopify"}


def closet_item(i, category, description, tags=("y2k",), color="black"):
    return {"item_id": i, "category": category, "type": category, "color": color,
            "style_tags": list(tags), "description": description}


def test_guess_category():
    assert guess_category("Vintage Levi's jean jacket") == "outerwear"
    assert guess_category("90s shirt dress") == "dress"
    assert guess_category("y2k baby tee") == "top"
    assert guess_category("mystery lot") is None


def test_rank_prefers_style_match_cheap_and_closet_gap():
    c = ctx()
    c["state"].update(
        style_profile={"tags": ["y2k"], "colors": ["pink"], "summary": "y2k"},
        budget_max=50,
        closet_items={"c1": closet_item("c1", "top", "white tee")},
        listings={
            "a": listing("a", "plain grey shirt", 45),
            "b": listing("b", "y2k pink mini skirt", 20),
            "c": listing("c", "y2k pink baby tee", 20),
        },
    )
    ranked = rank_products({}, c)["ranked"]
    assert [r["id"] for r in ranked] == ["b", "c", "a"]  # b fills the missing bottom
    assert "no bottom in the closet yet" in ranked[0]["reason"]


def test_disliked_listing_drops():
    c = ctx()
    c["state"].update(budget_max=50, listings={"a": listing("a", "y2k tee", 20),
                                                "b": listing("b", "y2k tee", 21)},
                      style_profile={"tags": ["y2k"], "colors": [], "summary": ""},
                      feedback=[{"rating": "down", "listing_ids": ["a"]}])
    assert rank_products({}, c)["ranked"][0]["id"] == "b"


def test_outfits_use_closet_pieces_and_say_what_is_missing():
    c = ctx()
    c["state"].update(
        style_profile={"tags": ["y2k"], "colors": [], "summary": ""},
        closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                      "s": closet_item("s", "shoes", "white sneakers", color="white")},
        listings={"t": listing("t", "y2k baby tee", 15), "d": listing("d", "slip dress", 30)},
    )
    rank_products({}, c)
    outfits = recommend_outfits({"occasion": "brunch"}, c)["outfits"]
    tee = next(o for o in outfits if o["listing_ids"][0] == "t")
    assert set(tee["closet_item_ids"]) == {"j", "s"} and "flare jeans" in tee["why"]
    assert tee["title"].endswith("for brunch")
    dress = next(o for o in outfits if o["listing_ids"][0] == "d")
    assert dress["closet_item_ids"] == ["s"]


def test_empty_closet_fills_from_other_listings():
    c = ctx()
    c["state"]["listings"] = {"t": listing("t", "baby tee", 15), "j": listing("j", "flare jeans", 25)}
    rank_products({}, c)
    first = recommend_outfits({}, c)["outfits"][0]
    assert set(first["listing_ids"]) == {"t", "j"} and "still need shoes" in first["why"]
