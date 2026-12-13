import base64
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from agent import ai, store
from agent.loop import new_state
from agent.tools.categories import guess_category
from agent.tools.closet import MAX_CLOSET, analyze_closet, save_closet
from agent.tools.memory import disliked_listing_ids, retrieve_memory, save_feedback
from agent.tools.ranking import rank_products, recommend_outfits
from agent.tools.style import analyze_style

PHOTO = base64.b64encode(b"\xff\xd8\xff fake jpeg").decode()


def ctx(user="u1", uploads=None, prefs=None):
    # the main search already ran, so the budget question is settled
    return {"user_id": user, "uploads": uploads or {}, "state": new_state(), "preferences": prefs or {},
            "asked_budget": True}


def listing(i, title, price):
    return {"id": i, "title": title, "price": price, "currency": "USD", "image_url": f"https://img.example.com/{i}.jpg",
            "url": f"https://example.com/{i}", "seller": "shop", "condition": ["secondhand"],
            "available": True, "source": "shopify"}


def closet_item(i, category, description, tags=("y2k",), color="black"):
    return {"item_id": i, "category": category, "type": category, "color": color,
            "style_tags": list(tags), "description": description, "embedding": None}


def test_guess_category():
    assert guess_category("Vintage Levi's jean jacket") == "outerwear"
    assert guess_category("90s shirt dress") == "dress"
    assert guess_category("y2k baby tee") == "top"
    assert guess_category("mystery lot") is None


def test_analyze_style_saves_profile_and_keeps_user_keywords(monkeypatch):
    monkeypatch.setattr(ai, "ask_json", lambda prompt, image=None: {
        "tags": ["Playful"], "colors": ["Pink", "Denim Blue"], "summary": "fun early 2000s looks"})
    c = ctx()
    out = analyze_style({"keywords": ["Y2K"]}, c)
    assert out["style_profile"]["tags"] == ["y2k", "playful"]
    assert store.load_user("u1")["style_profile"]["colors"] == ["pink", "denim blue"]
    assert c["state"]["style_profile"] == out["style_profile"]


def test_analyze_style_needs_some_input():
    assert "error" in analyze_style({}, ctx())


def test_analyze_style_prefers_explicit_keywords_and_cleans_model_output(monkeypatch):
    def analyze(prompt, image):
        assert image == PHOTO
        assert "minimalist, y2k" in prompt
        return {"tags": [" Y2K ", " Tailored ", None, "tailored"], "colors": "purple",
                "summary": "  Tailored garments with vintage details.  "}

    monkeypatch.setattr(ai, "ask_json", analyze)
    request = ctx(uploads={"board": PHOTO})
    out = analyze_style({"keywords": [" Minimalist ", "Y2K", "minimalist"], "image_id": "board"}, request)
    assert out["style_profile"] == {"tags": ["minimalist", "y2k", "tailored"], "colors": [],
                                    "summary": "Tailored garments with vintage details."}
    assert store.load_user("u1")["style_profile"] == request["state"]["style_profile"] == out["style_profile"]


def test_analyze_style_saves_explicit_keywords_when_model_is_unavailable():
    out = analyze_style({"keywords": [" Y2K ", "y2k", "minimalist"]}, ctx())
    assert out["style_profile"] == {"tags": ["y2k", "minimalist"], "colors": [], "summary": "y2k, minimalist"}
    assert "Saved your keywords" in out["note"]
    assert store.load_user("u1")["style_profile"] == out["style_profile"]


@pytest.mark.parametrize("raw", [[], {"tags": "y2k", "colors": [None], "summary": 123}, {}])
def test_analyze_style_does_not_replace_profile_for_unusable_moodboard(monkeypatch, raw):
    saved = {"tags": ["vintage"], "colors": ["black"], "summary": "Vintage basics."}
    store.update_user("u1", lambda record: record.update(style_profile=saved))
    request = ctx(uploads={"board": PHOTO})
    request["state"]["style_profile"] = saved
    monkeypatch.setattr(ai, "ask_json", lambda prompt, image: raw)

    out = analyze_style({"image_id": "board"}, request)

    assert "clearer image" in out["error"]
    assert store.load_user("u1")["style_profile"] == request["state"]["style_profile"] == saved


def test_analyze_style_reports_missing_moodboard_and_uses_keywords_when_available():
    assert "not found" in analyze_style({"image_id": "missing"}, ctx())["error"]
    out = analyze_style({"image_id": "missing", "keywords": ["minimalist"]}, ctx())
    assert out["style_profile"]["tags"] == ["minimalist"]
    assert "not found" in out["note"]


def test_analyze_style_reports_moodboard_outage_without_saving():
    request = ctx(uploads={"board": PHOTO})
    out = analyze_style({"image_id": "board"}, request)
    assert "retry" in out["error"]
    assert request["state"]["style_profile"] is None
    assert store.load_user("u1")["style_profile"] is None


def test_closet_photos_are_tagged_saved_and_come_back(monkeypatch):
    answers = iter([
        {"is_clothing": True, "category": "bottom", "type": "Jeans", "color": "Blue",
         "style_tags": ["Y2K"], "description": "low-rise flare jeans"},
        {"is_clothing": False},
    ])
    monkeypatch.setattr(ai, "ask_json", lambda prompt, image=None: next(answers))
    monkeypatch.setattr(ai, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    c = ctx(uploads={"a": PHOTO, "b": PHOTO})

    out = analyze_closet({"image_ids": ["a", "b", "missing"]}, c)
    assert len(out["items"]) == 1 and len(out["skipped"]) == 2
    assert out["items"][0]["type"] == "jeans"

    saved = save_closet({}, c)
    assert saved["saved"] == 1
    item_id = saved["item_ids"][0]
    assert store.photo_path("u1", item_id) is not None

    again = retrieve_memory({"query": "jeans"}, ctx())  # a new request, same user
    assert again["closet_items"][0]["item_id"] == item_id
    assert "embedding" not in again["closet_items"][0]


@pytest.mark.parametrize("bad_result", [
    {}, [], {"is_clothing": None}, {"is_clothing": "true", "type": "tee"},
    {"is_clothing": True, "type": "unclear", "category": "accessory"},
    {"is_clothing": True, "type": "mystery garment"},
])
def test_analyze_closet_skips_bad_model_results_and_keeps_valid_photo(monkeypatch, bad_result):
    valid = {"is_clothing": True, "category": " Top ", "type": " Baby Tee ",
             "color": None, "style_tags": " Y2K ", "description": {"value": "ignored"}}
    answers = iter([valid, bad_result])
    monkeypatch.setattr(ai, "ask_json", lambda prompt, image: next(answers))
    request = ctx(uploads={"good": PHOTO, "bad": PHOTO})

    result = analyze_closet({"image_ids": ["good", "bad"]}, request)

    item, = result["items"]
    assert (item["type"], item["category"], item["style_tags"]) == ("baby tee", "top", ["y2k"])
    assert item["color"] == item["description"] == ""
    assert result["skipped"][0]["image_id"] == "bad"
    assert "clearer photo" in result["skipped"][0]["reason"]
    assert save_closet({}, request)["item_ids"] == [item["item_id"]]
    assert len(store.load_user("u1")["closet"]) == 1


def test_closet_is_capped(monkeypatch):
    monkeypatch.setattr(ai, "embed", lambda texts: [[1.0] for _ in texts])
    store.update_user("u1", lambda r: r["closet"].extend(
        closet_item(f"c{n}", "top", "tee") for n in range(MAX_CLOSET - 1)))
    c = ctx()
    c["state"]["analyzed_items"] = {f"n{n}": closet_item(f"n{n}", "top", "tee") for n in range(3)}
    out = save_closet({}, c)
    assert out["saved"] == 1 and "full" in out["note"]
    assert len(store.load_user("u1")["closet"]) == MAX_CLOSET


def test_simultaneous_saves_compete_for_last_closet_slot(monkeypatch):
    store.update_user("u1", lambda r: r["closet"].extend(
        closet_item(f"c{n}", "top", "tee") for n in range(MAX_CLOSET - 1)))
    ready = Barrier(2)

    def embed(texts):
        ready.wait(timeout=5)
        return [[1.0] for _ in texts]

    monkeypatch.setattr(ai, "embed", embed)
    requests = {}
    for item_id in ("first", "second"):
        request = ctx(uploads={item_id: PHOTO})
        request["state"]["analyzed_items"][item_id] = dict(
            closet_item(item_id, "top", "tee"), image_id=item_id)
        requests[item_id] = request

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {item_id: pool.submit(save_closet, {}, request)
                   for item_id, request in requests.items()}
        results = {item_id: task.result() for item_id, task in pending.items()}

    assert sorted(result["saved"] for result in results.values()) == [0, 1]
    winner = next(item_id for item_id, result in results.items() if result["saved"])
    loser = next(item_id for item_id in results if item_id != winner)
    assert results[winner]["item_ids"] == [winner]
    assert results[loser]["item_ids"] == [] and "full" in results[loser]["note"]
    assert set(requests[winner]["state"]["closet_items"]) == {winner}
    assert requests[loser]["state"]["closet_items"] == {}
    assert len(store.load_user("u1")["closet"]) == MAX_CLOSET
    assert store.photo_path("u1", winner) is not None
    assert store.photo_path("u1", loser) is None


def test_repeated_save_does_not_duplicate_an_item(monkeypatch):
    monkeypatch.setattr(ai, "embed", lambda texts: [[1.0] for _ in texts])
    request = ctx()
    request["state"]["analyzed_items"]["new"] = closet_item("new", "top", "tee")

    assert save_closet({"item_ids": ["new", "new"]}, request)["item_ids"] == ["new"]
    assert save_closet({}, request)["saved"] == 0
    assert [item["item_id"] for item in store.load_user("u1")["closet"]] == ["new"]


def test_retrieve_memory_picks_relevant_items_by_embedding(monkeypatch):
    items = [dict(closet_item(f"c{n}", "top", f"item {n}"), embedding=[1.0, 0.0]) for n in range(8)]
    items[7]["embedding"] = [0.0, 1.0]
    store.update_user("u1", lambda r: r["closet"].extend(items))
    monkeypatch.setattr(ai, "embed", lambda texts: [[0.0, 1.0]])
    c = ctx(prefs={"budget_max": 40, "size": None})
    out = retrieve_memory({"query": "something"}, c)
    assert out["closet_items"][0]["item_id"] == "c7" and len(out["closet_items"]) == 6
    assert out["closet_size"] == 8 and len(c["state"]["closet_items"]) == 8
    # saved for the frontend's form and shown to the model, since this message sent it.
    # the loop, not retrieve_memory, sets this conversation's budget
    assert store.load_user("u1")["preferences"] == {"budget_max": 40}
    assert out["preferences"] == {"budget_max": 40} and c["state"]["budget_max"] is None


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


def test_disliked_listing_drops(monkeypatch):
    c = ctx()
    c["state"].update(budget_max=50, listings={"a": listing("a", "y2k tee", 20),
                                                "b": listing("b", "y2k tee", 21)},
                      style_profile={"tags": ["y2k"], "colors": [], "summary": ""})
    assert save_feedback({"rating": "down", "listing_ids": ["a"], "note": "too short"}, c) == {
        "saved": True, "items": ["y2k tee"]}
    c["state"]["feedback"] = store.load_user("u1")["feedback"]
    assert rank_products({}, c)["ranked"][0]["id"] == "b"
    assert "error" in save_feedback({"rating": "meh"}, c)


def feedback_ctx(*entries):
    c = ctx()
    c["state"].update(budget_max=50, feedback=list(entries), listings={
        "moto": listing("moto", "Black leather moto jacket", 30),
        "neon": listing("neon", "Neon green windbreaker", 30),
        "plain": listing("plain", "Grey wool coat", 30)})
    return c


def test_items_like_ones_liked_or_disliked_move_without_embeddings():
    c = feedback_ctx({"rating": "up", "listing_ids": ["old1"], "titles": ["Vintage black leather moto jacket"]},
                     {"rating": "down", "listing_ids": ["old2"], "titles": ["Neon green windbreaker size M"]})
    ranked = {r["id"]: r for r in rank_products({}, c)["ranked"]}
    assert ranked["moto"]["score"] > ranked["plain"]["score"] > ranked["neon"]["score"]
    assert "similar to something they liked" in ranked["moto"]["reason"]
    assert "similar to something they disliked" in ranked["neon"]["reason"]


def test_items_like_ones_liked_or_disliked_move_with_embeddings(monkeypatch):
    vectors = {"Edgy biker jacket": [1.0, 0.0, 0.0], "Highlighter yellow anorak": [0.0, 1.0, 0.0],
               "Black leather moto jacket": [0.9, 0.1, 0.0], "Neon green windbreaker": [0.1, 0.9, 0.0],
               "Grey wool coat": [0.0, 0.0, 1.0]}
    monkeypatch.setattr(ai, "embed", lambda texts: [vectors.get(t, [0.0, 0.0, 1.0]) for t in texts])
    # no shared words with the listings: only meaning connects them
    c = feedback_ctx({"rating": "up", "titles": ["Edgy biker jacket"]},
                     {"rating": "down", "titles": ["Highlighter yellow anorak"]})
    ranked = {r["id"]: r for r in rank_products({}, c)["ranked"]}
    assert ranked["moto"]["score"] > ranked["plain"]["score"] > ranked["neon"]["score"]


def test_disliked_item_never_fills_a_piece(monkeypatch):
    from agent.tools import search
    # the quick shoe search finds the same shoes the user turned down last time
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [
        listing("green", "Green kitty cafe shoes", 20), listing("boots", "Brown ankle boots", 35)])
    c = ctx()
    c["state"].update(
        search_source="shopify",
        feedback=[{"rating": "down", "listing_ids": ["green"], "titles": ["Green kitty cafe shoes"]}],
        closet_items={"j": closet_item("j", "bottom", "flare jeans")},
        listings={"t": listing("t", "Flannel shirt", 25)})
    rank_products({}, c)
    outfit = recommend_outfits({"extras": []}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["t", "boots"]


def test_no_feedback_leaves_scores_alone():
    scores = {r["score"] for r in rank_products({}, feedback_ctx())["ranked"]}
    assert len(scores) == 1  # same price, all outerwear: nothing to tell them apart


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
    assert tee["title"] == "Outfit 1"  # no "for brunch": the reply says what it is for
    dress = next(o for o in outfits if o["listing_ids"][0] == "d")
    assert dress["closet_item_ids"] == ["s"]


def test_empty_closet_fills_from_other_listings():
    c = ctx()
    c["state"]["listings"] = {"t": listing("t", "baby tee", 15), "j": listing("j", "flare jeans", 25)}
    rank_products({}, c)
    first = recommend_outfits({}, c)["outfits"][0]
    assert set(first["listing_ids"]) == {"t", "j"} and "still need shoes" in first["why"]


def test_extras_come_from_the_closet_only_when_asked():
    c = ctx()
    c["state"].update(
        closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                      "s": closet_item("s", "shoes", "white sneakers"),
                      "b": closet_item("b", "bag", "straw tote"),
                      "k": closet_item("k", "outerwear", "denim jacket")},
        listings={"t": listing("t", "y2k baby tee", 15)},
    )
    assert recommend_outfits({}, c)["outfits"][0]["closet_item_ids"] == ["j", "s"]

    outfit = recommend_outfits({"extras": ["bag", "bogus"]}, c)["outfits"][0]
    assert outfit["closet_item_ids"] == ["j", "s", "b"]
    assert "straw tote" in outfit["why"]


def test_extra_listings_finish_outfits_instead_of_leading_them():
    c = ctx()
    c["state"].update(
        closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                      "s": closet_item("s", "shoes", "white sneakers")},
        listings={"t1": listing("t1", "y2k baby tee", 15), "t2": listing("t2", "lace cami top", 18),
                  "b1": listing("b1", "leather shoulder bag", 12),
                  "b2": listing("b2", "straw tote bag", 14)},
    )
    rank_products({}, c)
    outfits = recommend_outfits({"extras": ["bag", "accessory"]}, c)["outfits"]

    assert {o["listing_ids"][0] for o in outfits} == {"t1", "t2"}  # bags never lead
    bags = [o["listing_ids"][1] for o in outfits]
    assert sorted(bags) == ["b1", "b2"]  # each outfit gets its own bag when there are enough
    assert all("still need" not in o["why"] for o in outfits)  # no accessory found, skipped quietly


def test_extras_nobody_covers_are_searched_for(monkeypatch):
    from agent.tools import search
    queries = []

    def fake_catalog(query, **kw):
        queries.append((query, kw["budget_max"]))
        return [listing("tote", "Straw tote bag", 18), listing("scarf", "Silk scarf", 12),
                listing("pricey", "Leather bag", 90)]

    monkeypatch.setattr(search, "shopify_search", fake_catalog)
    c = ctx()
    c["state"].update(
        budget_max=50, search_source="shopify",
        style_profile={"tags": ["romantic", "vintage", "soft"], "colors": [], "summary": ""},
        closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                      "s": closet_item("s", "shoes", "white sneakers")},
        listings={"t": listing("t", "lace cami top", 15)},
    )
    rank_products({}, c)
    outfit = recommend_outfits({"extras": ["bag"]}, c)["outfits"][0]

    # $50 budget minus the $15 top. one bag only, so it tries the plain item search too
    assert queries == [("romantic vintage bag", 35), ("bag", 35)]
    assert c["state"]["budget_max"] == 50  # the lower cap is for that search only
    assert outfit["listing_ids"] == ["t", "tote"] and outfit["total"] == 33
    # off-category and over-budget results don't stick around for the frontend
    assert set(c["state"]["listings"]) == {"t", "tote"}
    assert c["state"]["search_source"] == "shopify"


def test_missing_shoes_are_searched_for_instead_of_left_out(monkeypatch):
    from agent.tools import search
    queries = []

    def fake_catalog(query, **kw):
        queries.append(query)
        if "shoes" not in query:
            return []
        return [listing("pumps", "Designer lace pumps", 175), listing("boots", "Brown ankle boots", 30)]

    monkeypatch.setattr(search, "shopify_search", fake_catalog)
    c = ctx()
    c["state"].update(
        search_source="shopify",
        closet_items={"t": closet_item("t", "top", "pink camisole"),
                      "j": closet_item("j", "bottom", "beige skirt")},
        listings={"coat": listing("coat", "Wool trench coat", 35)},
    )
    rank_products({}, c)
    outfit = recommend_outfits({"extras": []}, c)["outfits"][0]

    assert queries == ["shoes"]
    assert outfit["closet_item_ids"] == ["t", "j"]
    assert outfit["listing_ids"] == ["coat", "boots"]
    assert "still need" not in outfit["why"]


def budget_outfit(budget, listings, extras=()):
    c = ctx()
    c["state"].update(budget_max=budget,
                      closet_items={"t": closet_item("t", "top", "pink camisole"),
                                    "j": closet_item("j", "bottom", "beige skirt")},
                      listings={l["id"]: l for l in listings})
    rank_products({}, c)
    return recommend_outfits({"listing_ids": ["coat"], "extras": list(extras)}, c)["outfits"][0]


def test_outfit_total_stays_within_budget_and_drops_extras_first():
    outfit = budget_outfit(60, [listing("coat", "Wool trench coat", 35),
                                listing("boots", "Brown ankle boots", 20),
                                listing("bag", "Leather shoulder bag", 15)], extras=["bag"])
    assert outfit["listing_ids"] == ["coat", "boots"] and outfit["total"] == 55
    assert "still need" not in outfit["why"]

    outfit = budget_outfit(75, [listing("coat", "Wool trench coat", 35),
                                listing("boots", "Brown ankle boots", 20),
                                listing("bag", "Leather shoulder bag", 15)], extras=["bag"])
    assert outfit["listing_ids"] == ["coat", "boots", "bag"] and outfit["total"] == 70


def test_required_piece_picks_an_affordable_option():
    outfit = budget_outfit(60, [listing("coat", "Wool trench coat", 35),
                                listing("boots", "Brown ankle boots", 40),
                                listing("flats", "Black ballet flats", 18)])
    assert outfit["listing_ids"] == ["coat", "flats"] and outfit["total"] == 53


def test_required_piece_over_budget_is_explained():
    outfit = budget_outfit(40, [listing("coat", "Wool trench coat", 35),
                                listing("boots", "Brown ankle boots", 20)])
    assert outfit["listing_ids"] == ["coat"] and outfit["total"] == 35
    assert "none found fit the rest of the $40 budget" in outfit["why"]


def test_required_pieces_keep_money_for_each_other():
    c = ctx()
    c["state"].update(budget_max=50, style_profile={"tags": ["designer", "flare"], "colors": [], "summary": ""},
                      listings={
        "tee": listing("tee", "Graphic tee", 10),
        "jeans1": listing("jeans1", "Designer flare jeans", 28),
        "jeans2": listing("jeans2", "Straight leg jeans", 15),
        "shoes": listing("shoes", "White sneakers", 20)})
    ranked = [r["id"] for r in rank_products({}, c)["ranked"]]
    assert ranked.index("jeans1") < ranked.index("jeans2")  # the pricier jeans are the better match
    outfit = recommend_outfits({"listing_ids": ["tee"], "extras": []}, c)["outfits"][0]
    # jeans1 would fit on its own, but then the sneakers couldn't
    assert outfit["listing_ids"] == ["tee", "jeans2", "shoes"] and outfit["total"] == 45


def test_extras_search_never_uses_placeholder_backup_data():
    c = ctx()  # the catalog is offline in tests, so the search falls back
    c["state"].update(search_source="shopify",
                      closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                                    "s": closet_item("s", "shoes", "white sneakers")},
                      listings={"t": listing("t", "lace cami top", 15)})
    outfit = recommend_outfits({"extras": ["bag", "outerwear"]}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["t"]
    assert set(c["state"]["listings"]) == {"t"} and c["state"]["search_source"] == "shopify"


def test_dress_outerwear_comes_from_listings_only_when_asked():
    c = ctx()
    c["state"].update(
        closet_items={"s": closet_item("s", "shoes", "strappy sandals")},
        listings={"d": listing("d", "floral slip dress", 30), "k": listing("k", "cropped denim jacket", 25)},
    )
    rank_products({}, c)
    assert recommend_outfits({"listing_ids": ["d"]}, c)["outfits"][0]["listing_ids"] == ["d"]
    outfit = recommend_outfits({"extras": ["outerwear"]}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["d", "k"] and outfit["closet_item_ids"] == ["s"]


def test_outfit_prefers_owned_piece_matching_the_current_request():
    c = ctx()
    c["state"].update(
        style_profile={"tags": ["minimalist"], "colors": ["black"], "summary": ""},
        closet_items={
            "black": closet_item("black", "bottom", "black trousers", ("minimalist",)),
            "purple": closet_item("purple", "bottom", "purple trousers", ("statement",), "purple"),
            "shoe": closet_item("shoe", "shoes", "cream sneakers", color="cream"),
        },
        listings={"j": listing("j", "Denim jacket", 30)},
    )
    assert recommend_outfits({}, c)["outfits"][0]["closet_item_ids"] == ["black", "shoe"]

    c["shopping_request"] = "Pair the jacket with purple statement trousers."
    outfit = recommend_outfits({}, c)["outfits"][0]
    assert outfit["closet_item_ids"] == ["purple", "shoe"]
    assert "purple trousers" in outfit["why"]


def test_rank_excludes_requested_color_even_if_listing_id_is_supplied():
    request = ctx()
    request["shopping_request"] = "Find me a jacket, but no purple jackets."
    request["state"]["listings"] = {
        "purple": listing("purple", "Purple jacket", 20),
        "black": listing("black", "Black jacket", 20),
    }
    assert [r["id"] for r in rank_products({"listing_ids": ["purple", "black"]}, request)["ranked"]] == ["black"]
    assert recommend_outfits({"listing_ids": ["purple"]}, request)["outfits"] == []


def test_outfit_excludes_purple_trousers_but_can_use_other_purple_pieces():
    request = ctx()
    request["shopping_request"] = "Pair the jacket with anything except my purple trousers."
    request["state"]["listings"] = {"j": listing("j", "Purple denim jacket", 30)}
    request["state"]["closet_items"] = {
        "black": closet_item("black", "bottom", "black trousers"),
        "purple": closet_item("purple", "bottom", "purple trousers", color="purple"),
        "shoe": closet_item("shoe", "shoes", "purple sneakers", color="purple"),
    }

    outfit = recommend_outfits({}, request)["outfits"][0]

    assert outfit["closet_item_ids"] == ["black", "shoe"]
    assert outfit["listing_ids"] == ["j"]
    assert "purple trousers" not in outfit["why"]


def test_outfit_excludes_owned_y2k_trousers_by_style_tag():
    request = ctx()
    request["shopping_request"] = "Pair the jacket with anything except my Y2K trousers."
    request["state"]["listings"] = {"j": listing("j", "Y2K denim jacket", 30)}
    request["state"]["closet_items"] = {
        "flare": closet_item("flare", "bottom", "flare trousers", ("y2k",)),
        "straight": closet_item("straight", "bottom", "straight trousers", ("classic",)),
        "shoe": closet_item("shoe", "shoes", "platform sneakers", ("y2k",)),
    }

    outfit = recommend_outfits({}, request)["outfits"][0]

    assert outfit["closet_item_ids"] == ["straight", "shoe"]
    assert outfit["listing_ids"] == ["j"]


def test_feedback_counts_later_in_the_same_request():
    # "not outfit 1, show me something else": the thumbs down must shape this answer too
    c = ctx()
    retrieve_memory({"query": ""}, c)
    c["state"].update(budget_max=100, listings={
        "top": listing("top", "y2k baby tee", 20),
        "red": listing("red", "red mesh cargo pants", 20),
        "blue": listing("blue", "blue wide leg jeans", 20)})
    before = {r["id"]: r["score"] for r in rank_products({}, c)["ranked"]}

    assert save_feedback({"rating": "down", "listing_ids": ["red"]}, c)["saved"]
    after = {r["id"]: r["score"] for r in rank_products({}, c)["ranked"]}
    assert after["red"] < before["red"]

    outfit = recommend_outfits({"listing_ids": ["top"], "extras": []}, c)["outfits"][0]
    assert "red" not in outfit["listing_ids"] and "blue" in outfit["listing_ids"]


@pytest.mark.parametrize("title", [
    "Left & Right Shoe Stickers", "Shoe Laces 2 pairs", "Shoe Rack Organizer", "Felt laptop bag",
    "Vintage dress sewing pattern", "Croc Shoe Charm", "Cedar Shoe Tree", "Rainbow Shoe Lace", "Shoe Dust Bag",
    "Sneaker Cleaning Kit", "Boot Brush", "Shoe Covers", "Key chain bag charm", "Dress SVG Cut File",
    "Garment bag", "Shoe-lace"])
def test_things_for_shoes_and_bags_are_not_clothing(title):
    assert guess_category(title) is None


@pytest.mark.parametrize("title, category", [
    ("Garment Dyed Heavyweight Tee", "top"), ("Leopard Pattern Blouse", "top"),
    ("Palm Trees Print Shirt", "top"), ("Baby Doll Dress", "dress"), ("Combat Boots with Red Laces", "shoes"),
    ("Gold Charm Bracelet with Charms", "accessory"), ("Polish Wool Coat", "outerwear"),
    ("Black lace top", "top"), ("Lace-up ankle boots", "shoes"), ("Lace midi dress", "dress"),
    ("Midi dress lace trim", "dress"),
    # an item word before another only describes it
    ("US Navy White Service Dress Trousers", "bottom"), ("Black leather dress shoes", "shoes"),
    ("Oxford dress shirt", "top"), ("Dress pants", "bottom"), ("90s shirt dress", "dress"),
    ("Boot cut jeans", "bottom"), ("Cardigan sweater", "outerwear")])
def test_clothing_keeps_its_category(title, category):
    assert guess_category(title) == category


def test_a_listing_of_unknown_kind_gets_nothing_required_around_it(monkeypatch):
    from agent.tools import search
    searched = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: searched.append(q) or [])
    c = ctx()
    c["state"].update(search_source="shopify",
                      closet_items={"t": closet_item("t", "top", "white blouse"),
                                    "j": closet_item("j", "bottom", "jeans")},
                      listings={"x": listing("x", "Garment dyed heavyweight", 25)})
    outfit = recommend_outfits({"extras": []}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["x"] and outfit["closet_item_ids"] == [] and searched == []
    assert "still need" not in outfit["why"]


def test_cheap_accessories_can_fill_a_piece(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [listing("belt", "Thrifted leather belt", 3)])
    c = ctx()
    c["state"].update(search_source="shopify",
                      closet_items={"j": closet_item("j", "bottom", "flare jeans"),
                                    "s": closet_item("s", "shoes", "white sneakers")},
                      listings={"t": listing("t", "y2k baby tee", 15)})
    outfit = recommend_outfits({"extras": ["accessory"]}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["t", "belt"]


def test_missing_piece_search_skips_shoe_stickers_and_prefers_the_occasion(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [
        listing("stickers", "Left & Right Shoe Stickers", 4), listing("laces", "Shoe Laces", 5),
        listing("boots", "Brown ankle boots", 30), listing("heels", "Satin wedding heels", 42)])
    c = ctx()
    c["shopping_request"] = "an outfit for a wedding"
    c["state"].update(budget_max=100, search_source="shopify",
                      listings={"d": listing("d", "Floral midi dress", 25)})
    out = recommend_outfits({"occasion": "wedding guest", "extras": []}, c)
    outfit = out["outfits"][0]
    assert outfit["listing_ids"] == ["d", "heels"] and outfit["total"] == 67
    assert set(c["state"]["listings"]) == {"d", "boots", "heels"}


def test_placeholder_listings_from_the_main_search_never_fill_a_piece():
    placeholder = dict(listing("fb-4", "PLACEHOLDER pleated midi skirt", 22), source="fallback_dataset")
    c = ctx()  # the catalog is offline in tests, so the missing-piece searches fall back too
    c["state"].update(search_source="shopify",
                      closet_items={"s": closet_item("s", "shoes", "white sneakers")},
                      listings={"t": listing("t", "lace cami top", 15), "fb-4": placeholder})
    rank_products({}, c)
    out = recommend_outfits({"listing_ids": ["t"], "extras": ["bag"]}, c)
    outfit = out["outfits"][0]
    assert outfit["listing_ids"] == ["t"] and "still need bottom" in outfit["why"]
    assert "note" not in out


def test_outfits_list_each_listing_with_its_real_price_and_category(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [listing("shoes", "Green suede shoes", 42)])
    c = ctx()
    c["state"].update(search_source="shopify",
                      closet_items={"j": closet_item("j", "bottom", "flare jeans")},
                      listings={"t": listing("t", "y2k baby tee", 15)})
    out = recommend_outfits({"extras": []}, c)
    assert out["outfits"][0]["listings"] == [
        {"id": "t", "title": "y2k baby tee", "price": 15, "category": "top"},
        {"id": "shoes", "title": "Green suede shoes", "price": 42, "category": "shoes"}]


def test_missing_piece_search_uses_the_occasion_and_drops_near_free_items(monkeypatch):
    from agent.tools import search
    queries = []

    def fake_catalog(query, **kw):
        queries.append(query)
        return [listing("cheap", "Ballet flats", 2), listing("heels", "Satin block heels", 38)]

    monkeypatch.setattr(search, "shopify_search", fake_catalog)
    c = ctx()
    c["state"].update(search_source="shopify",
                      style_profile={"tags": ["romantic", "feminine"], "colors": [], "summary": ""},
                      listings={"d": listing("d", "Floral midi dress", 25)})
    outfit = recommend_outfits({"occasion": "wedding", "extras": []}, c)["outfits"][0]
    # a dress implies the women's section. one usable shoe, so the plain search runs too
    assert queries == ["women's wedding shoes", "women's shoes"]
    assert outfit["listing_ids"] == ["d", "heels"]


def test_a_single_item_request_buys_nothing_else(monkeypatch):
    from agent.tools import search
    searched = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: searched.append(q) or [])
    c = ctx()
    c["state"].update(search_source="shopify",
                      closet_items={"j": closet_item("j", "bottom", "flare jeans")},
                      listings={"t": listing("t", "White cotton tee", 15),
                                "s": listing("s", "Black ankle boots", 30)})
    rank_products({}, c)
    outfit = recommend_outfits({"listing_ids": ["t"], "extras": ["bag"], "single_item": True}, c)["outfits"][0]
    # just the tee: the jeans in the closet aren't attached to it
    assert outfit["listing_ids"] == ["t"] and outfit["closet_item_ids"] == []
    assert "still need" not in outfit["why"] and searched == []


def test_the_same_reaction_twice_is_saved_once():
    c = ctx()
    c["state"]["listings"] = {"a": listing("a", "Wool coat", 40)}
    first = save_feedback({"rating": "down", "listing_ids": ["a"]}, c)
    again = save_feedback({"rating": "down", "listing_ids": ["a"]}, c)  # a double click
    noted = save_feedback({"rating": "down", "listing_ids": ["a"], "note": "too formal"}, c)
    assert first["saved"] and "already saved" in again["note"] and "already saved" in noted["note"]
    saved = store.load_user("u1")["feedback"]
    assert len(saved) == 1 and saved[0]["note"] == "too formal"  # the later note isn't lost
    assert len(c["state"]["feedback"]) == 1


def feedback_notes(*calls):
    c = ctx()
    c["state"]["listings"] = {"a": listing("a", "Wool coat", 40), "b": listing("b", "Pastel skirt", 20)}
    for args in calls:
        save_feedback(args, c)
    return [(f["rating"], f["listing_ids"], f["note"]) for f in store.load_user("u1")["feedback"]]


def test_separate_reactions_are_all_saved():
    # an outfit dislike, then a general preference: not filed against the outfit's items
    assert feedback_notes({"rating": "down", "listing_ids": ["a", "b"], "note": "too formal"},
                          {"rating": "down", "note": "I hate pastels"}) == [
        ("down", ["a", "b"], "too formal"), ("down", [], "I hate pastels")]
    store.update_user("u1", lambda r: r.update(feedback=[]))
    # two different notes with no items
    assert len(feedback_notes({"rating": "down", "note": "too formal"},
                              {"rating": "down", "note": "also no pastels"})) == 2
    store.update_user("u1", lambda r: r.update(feedback=[]))
    # the same item with a new note
    assert len(feedback_notes({"rating": "down", "listing_ids": ["a"], "note": "too pricey"},
                              {"rating": "down", "listing_ids": ["a"], "note": "wrong color"})) == 2
    store.update_user("u1", lambda r: r.update(feedback=[]))
    # down, up, down: the last one counts, so the coat ends up disliked
    saved = feedback_notes({"rating": "down", "listing_ids": ["a"]}, {"rating": "up", "listing_ids": ["a"]},
                           {"rating": "down", "listing_ids": ["a"]})
    assert [r for r, _, _ in saved] == ["down", "up", "down"]
    assert disliked_listing_ids(store.load_user("u1")["feedback"]) == {"a"}


def test_a_listing_in_a_liked_and_a_disliked_outfit_still_fills_a_piece():
    c = ctx()
    c["state"].update(
        feedback=[{"rating": "up", "listing_ids": ["t", "boots"]},
                  {"rating": "down", "listing_ids": ["coat", "boots"]}],
        closet_items={"j": closet_item("j", "bottom", "flare jeans")},
        listings={"t2": listing("t2", "Striped tee", 20), "boots": listing("boots", "Brown ankle boots", 30)})
    rank_products({}, c)
    outfit = recommend_outfits({"listing_ids": ["t2"], "extras": []}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["t2", "boots"]


def test_dress_trousers_get_a_top_and_shoes(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [])
    c = ctx()
    c["state"].update(search_source="shopify", budget_max=100, listings={
        "pants": listing("pants", "US Navy White Service Dress Trousers", 41),
        "tee": listing("tee", "White Classic Logo T-Shirt", 13),
        "shoes": listing("shoes", "White Low Top Athletic Shoes", 14)})
    outfit = recommend_outfits({"listing_ids": ["pants"], "extras": []}, c)["outfits"][0]
    assert outfit["listing_ids"] == ["pants", "tee", "shoes"]


@pytest.mark.parametrize("message, expected", [
    ("a jacket for fall, no red or orange please, under $90", {("red", None), ("orange", None)}),
    ("no red today", {("red", None)}),
    ("nothing red or orange", {("red", None), ("orange", None)}),
    ("not red", {("red", None)}),
    ("no red jackets", {("red", "outerwear")}),
])
def test_exclusions_read_from_the_message(message, expected):
    from agent.tools.exclusions import request_exclusions
    assert request_exclusions({"shopping_request": message}) == expected


@pytest.mark.parametrize("title, excluded", [
    ("Jacket In Copper", True), ("Burgundy wool coat", True), ("Rust corduroy jacket", True),
    ("Navy peacoat", False), ("Black trench", False),
])
def test_shades_count_as_their_colour(title, excluded):
    from agent.tools.exclusions import matches_exclusion, request_exclusions
    found = request_exclusions({"shopping_request": "a jacket, no red or orange please"})
    assert matches_exclusion(found, title, "outerwear") is excluded


def test_retrieve_memory_counts_the_whole_closet_by_category(monkeypatch):
    items = [closet_item(f"t{n}", "top", f"tee {n}") for n in range(7)] + [closet_item("s1", "shoes", "boots")]
    store.update_user("u1", lambda r: r["closet"].extend(items))
    monkeypatch.setattr(ai, "embed", lambda texts: [[1.0, 0.0]] * len(texts))
    out = retrieve_memory({"query": "boots"}, ctx())
    assert len(out["closet_items"]) == 6  # only some items are shown
    assert out["closet_categories"] == {"shoes": 1, "top": 7}  # but all are counted


def _extra_queries(monkeypatch, main_titles, request="an outfit for a party under $120", prefs=None):
    from agent.tools import search
    queries = []
    monkeypatch.setattr(search, "shopify_search",
                        lambda query, **kw: queries.append(query) or [listing("j", "Black blazer", 30)])
    c = ctx(prefs=prefs or {})
    c["shopping_request"] = request
    c["state"].update(search_source="shopify", budget_max=120.0,
                      listings={f"m{n}": listing(f"m{n}", t, 40) for n, t in enumerate(main_titles)})
    recommend_outfits({"extras": ["outerwear"]}, c)
    return queries


def test_extra_pieces_search_the_main_pieces_section(monkeypatch):
    assert _extra_queries(monkeypatch, ["Floral midi dress"])[0].startswith("women's ")
    assert _extra_queries(monkeypatch, ["Men's oxford shirt"])[0].startswith("men's ")
    # mixed or unclear: no section, as before
    assert not _extra_queries(monkeypatch, ["Floral midi dress", "Men's oxford shirt"])[0].startswith(("women's", "men's"))
    assert not _extra_queries(monkeypatch, ["Grey hoodie"])[0].startswith(("women's", "men's"))


def test_extra_pieces_for_a_wedding_guest_are_formal(monkeypatch):
    queries = _extra_queries(monkeypatch, ["Black cocktail dress"], request="an outfit for my cousin's wedding")
    assert "women's formal light jacket" in queries and "women's formal shoes" in queries


def test_missing_pieces_are_searched_when_the_only_option_is_a_lead_or_too_expensive(monkeypatch):
    """A main search with one $130 shoe and pants that lead their own outfit used to count as
    "shoes and bottoms covered", so nothing was searched and every outfit came back incomplete."""
    from agent.tools import search
    queries = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: queries.append(q) or [
        listing("cheap-shoe", "Black leather loafers", 25), listing("cheap-pant", "Black wool trousers", 22)])
    c = ctx()
    c["shopping_request"] = "find me a work outfit under $150"
    found = {"shirt": listing("shirt", "Solid work shirt", 12), "pants": listing("pants", "Straight leg trousers", 30),
             "blouse": listing("blouse", "Cream blouse", 15), "shoe": listing("shoe", "Adaptive shoe", 129.99)}
    c["state"].update(budget_max=150.0, search_source="shopify", listings=found,
                      ranked=[{"id": i, "category": guess_category(l["title"])} for i, l in found.items()])
    outfits = recommend_outfits({"extras": []}, c)["outfits"]
    # a work outfit searches for office pieces, not "work pants" and "work shoes"
    assert any("trousers" in q for q in queries) and any("loafers" in q for q in queries)
    for o in outfits:
        assert len(o["listings"]) == 3, o["why"]  # a top, a bottom and shoes
        assert o["total"] <= 150 and "still need" not in o["why"]


def test_shoes_whose_title_doesnt_say_so_are_recognised_by_their_size_option():
    from agent.tools.categories import listing_category
    from agent.tools.shopify import _to_listing
    variant = {"id": "v1", "price": {"amount": 8400, "currency": "USD"}, "url": "https://x.com/v1",
               "condition": ["secondhand"], "options": [{"name": "Condition", "label": "Like New"}]}
    running_shoe = _to_listing({"id": "p1", "title": "Glycerin 23", "variants": [variant],
                                "options": [{"name": "Numeric shoe size", "values": [{"label": "6.0"}]}]})
    plain = _to_listing({"id": "p2", "title": "Ghost 17", "variants": [variant], "options": []})
    tee = _to_listing({"id": "p3", "title": "White cotton tee", "variants": [variant],
                       "options": [{"name": "Numeric shoe size"}]})  # the title wins
    assert listing_category(running_shoe) == "shoes"
    assert listing_category(plain) is None
    assert listing_category(tee) == "top"


def test_a_fall_boot_request_shows_just_boots_not_outfits_with_the_closet(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [])
    c = ctx()
    c["shopping_request"] = "find me a fall boot"
    c["state"].update(search_source="shopify", budget_max=120.0,
                      closet_items={"j": closet_item("j", "bottom", "flare jeans")},
                      listings={"b1": listing("b1", "Brown leather ankle boots", 45),
                                "b2": listing("b2", "Black suede chelsea boots", 38)})
    rank_products({}, c)
    # the model forgot single_item: the code still recognises the request
    outfits = recommend_outfits({"extras": []}, c)["outfits"]
    for outfit in outfits:
        assert len(outfit["listing_ids"]) == 1 and outfit["closet_item_ids"] == []
        assert outfit["single"] is True
    assert [o["title"] for o in outfits] == ["Option 1", "Option 2"]  # not "Outfit"


def test_feedback_on_an_option_finds_it():
    from agent.tools.memory import _find_outfit, mentioned_outfits
    shown = [{"title": "Option 1"}, {"title": "Option 2"}]
    assert _find_outfit("option 2", shown) == {"title": "Option 2"}
    assert _find_outfit("Outfit 2", shown) == {"title": "Option 2"}  # the model may still say outfit
    assert mentioned_outfits("I love option 2 but not the first one", shown) == ["Option 2", "Option 1"]


def test_a_matching_set_is_not_a_bottom_or_a_top():
    from agent.tools.categories import guess_category
    for title in ["Big & Tall Men's Simple Solid Color Blue Shirt Shorts Set",
                  "Women's 2 Piece Outfit Crop Top and Pants", "Linen co-ord shorts", "Two-piece skirt suit"]:
        assert guess_category(title) is None, title
    assert guess_category("Gold earrings set") == "accessory"  # jewelry sets are still accessories
    assert guess_category("Sunset print tee") == "top"


def test_a_work_outfit_is_finished_with_office_shoes_not_sneakers(monkeypatch):
    from agent.tools import search
    queries = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: queries.append(q) or [
        listing("loafer", "Black leather loafers", 30), listing("flat", "Tan ballet flats", 25),
        listing("runner", "Nike running sneakers", 20)])
    c = ctx()
    c["shopping_request"] = "find me a work outfit under $150"
    found = {"blouse": listing("blouse", "Cream silk blouse", 15),
             "trouser": listing("trouser", "Black wool trousers", 30),
             "sneaker": listing("sneaker", "Puma suede sneakers", 22),
             "set": listing("set", "Blue shirt shorts set", 40)}
    c["state"].update(budget_max=150.0, search_source="shopify", listings=found,
                      ranked=[{"id": i, "category": guess_category(l["title"])} for i, l in found.items()])
    outfits = recommend_outfits({"listing_ids": ["blouse"], "extras": []}, c)["outfits"]
    shoes = [l["title"] for o in outfits for l in o["listings"] if l["category"] == "shoes"]
    assert shoes and not any("sneakers" in t.lower() for t in shoes)
    assert not any(l["id"] == "set" for o in outfits for l in o["listings"])
    assert any("loafers" in q for q in queries)


def test_a_wedding_guest_still_gets_formal_shoes_not_loafers(monkeypatch):
    from agent.tools import search
    queries = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: queries.append(q) or [])
    c = ctx()
    c["shopping_request"] = "an outfit for a wedding I'm a guest at"
    c["state"].update(search_source="shopify", listings={"d": listing("d", "Green satin midi dress", 40)})
    rank_products({}, c)
    recommend_outfits({"extras": []}, c)
    assert any("formal shoes" in q for q in queries) and not any("loafers" in q for q in queries)


def test_a_work_outfit_search_looks_for_office_clothes_not_workwear():
    from agent.tools.search import office_query
    assert office_query("women's work blouse", {"shopping_request": "find me a work outfit"}) == "women's office blouse"
    assert office_query("work boots", {"shopping_request": "find me steel toe work boots"}) == "work boots"


def test_closet_sneakers_dont_finish_a_cocktail_outfit(monkeypatch):
    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: [])
    c = ctx()
    c["shopping_request"] = "an outfit for a cocktail party"
    c["state"].update(search_source="shopify",
                      closet_items={"s": closet_item("s", "shoes", "chunky white platform sneakers"),
                                    "h": closet_item("h", "shoes", "black strappy heels")},
                      listings={"d": listing("d", "Black cocktail dress", 40)})
    rank_products({}, c)
    outfit = recommend_outfits({"extras": []}, c)["outfits"][0]
    assert outfit["closet_item_ids"] == ["h"]


def test_only_closet_sneakers_means_shoes_are_searched_for_a_cocktail_outfit(monkeypatch):
    from agent.tools import search
    queries = []
    monkeypatch.setattr(search, "shopify_search", lambda q, **kw: queries.append(q) or [
        listing("heel", "Black strappy heels", 30), listing("pump", "Nude pumps", 28)])
    c = ctx()
    c["shopping_request"] = "an outfit for a cocktail party"
    c["state"].update(search_source="shopify",
                      closet_items={"s": closet_item("s", "shoes", "chunky white platform sneakers")},
                      listings={"d": listing("d", "Black cocktail dress", 40)})
    rank_products({}, c)
    outfit = recommend_outfits({"extras": []}, c)["outfits"][0]
    assert outfit["closet_item_ids"] == [] and outfit["listing_ids"][1] in {"heel", "pump"}


def test_listings_without_a_photo_are_never_shown():
    from agent.tools.search import search_products
    found = [{**listing("pic", "Black ankle boots", 30)},
             {**listing("none", "Brown ankle boots", 25), "image_url": None},
             {**listing("blank", "Tan ankle boots", 20), "image_url": "  "}]
    c = ctx()
    result = search_products({"query": "ankle boots"}, c, _search=lambda *a, **kw: found)
    assert [l["id"] for l in result["listings"]] == ["pic"]
