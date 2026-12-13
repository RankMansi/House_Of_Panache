import pytest

from agent import ai, run_agent, store
from agent.llm import DEMO_SCRIPT, FakeLLM
from agent.tools import TOOLS
from agent.tools.search import asks_budget, conversation_budget, search_products
from agent.tools.eligibility import valid_merchant_url
from agent.tools.shopify import CatalogError, _to_listing
from run_demo import scripted_model


def listing(i, price, condition=("secondhand",)):
    return {"id": f"s{i}", "title": f"y2k top {i}", "price": price, "currency": "USD",
            "image_url": f"https://img.example.com/{i}.jpg", "url": f"https://example.com/{i}", "seller": "shop",
            "condition": list(condition), "available": True, "source": "shopify"}


def tools_with_search(fake_search, budget_question_done=True):
    """Most tests are about something else, so by default the budget question was
    already asked earlier in the conversation and search goes ahead."""
    def search(args, ctx):
        if budget_question_done:
            ctx["asked_budget"] = True
        return search_products(args, ctx, _search=fake_search)

    tools = dict(TOOLS)
    tools["search_products"] = search
    return tools


def test_full_run_calls_tools_in_order():
    tools = tools_with_search(lambda q, **kw: [listing(1, 20), listing(2, 35)])
    events = []
    result = run_agent("y2k tops under $50", "u1", FakeLLM(DEMO_SCRIPT), tools=tools,
                       on_progress=events.append)
    assert [t["tool"] for t in result["trace"]] == [
        "retrieve_memory", "search_products", "rank_products", "recommend_outfits"]
    assert result["search_source"] == "shopify"
    assert result["outfits"] and result["outfits"][0]["listings"][0]["url"].startswith("https://")
    assert events[-1] == {"type": "done"}


def test_scripted_demo_uses_current_query_without_adding_outfit_extras():
    message = "Find vintage jeans under $50"
    seen = []

    def find(query, **kwargs):
        seen.append(query)
        return [dict(listing(1, 20), title="Vintage jeans"),
                dict(listing(2, 15), title="Vintage cardigan")]

    result = run_agent(message, "u1", scripted_model(message), tools=tools_with_search(find))

    assert seen == [message]
    assert result["outfits"]
    assert all(len(outfit["listings"]) == 1 for outfit in result["outfits"])


@pytest.mark.parametrize(("message", "single_item"), [
    ("Build an outfit with vintage jeans under $50", False),
    ("Find vintage jeans under $50, not a full outfit", True),
])
def test_scripted_demo_distinguishes_outfits_from_single_item_requests(message, single_item):
    model = scripted_model(message)
    for _ in range(2):
        model.complete([], [])
    call, = model.complete([], []).tool_calls
    assert call.name == "recommend_outfits"
    assert call.args["single_item"] is single_item


def test_catalog_search_keeps_only_confirmed_usd_prices():
    found = [listing(1, 50), dict(listing(2, 10), currency="CAD"),
             dict(listing(3, 10), currency=None), listing(4, 51)]
    request = {"shopping_request": "tops under $50", "state": {"listings": {}}}
    result = search_products({"query": "tops", "budget_max": 50}, request,
                             _search=lambda query, **kwargs: found)

    assert [item["id"] for item in result["listings"]] == ["s1"]
    assert list(request["state"]["listings"]) == ["s1"]
    assert _to_listing({"variants": [{"id": "missing", "price": {"amount": 1000}}]})["currency"] is None


@pytest.mark.parametrize("link", [
    None, "", "javascript:alert(1)", "/products/jacket", "https://", "https://vendor.example:bad/a",
    "https://user@vendor.example/a", "https://vendor.example/a\n", "https://vendor..example/a",
])
def test_live_listings_need_a_valid_merchant_link(link):
    candidate = dict(listing(1, 20), url=link)
    result = run_agent("Find tops under $50", "u1", FakeLLM(DEMO_SCRIPT),
                       tools=tools_with_search(lambda q, **kwargs: [candidate]))

    assert result["listings"] == result["outfits"] == []
    assert not valid_merchant_url(link)


@pytest.mark.parametrize(("request_text", "history", "form"), [
    ("Find a jacket under $50 in size M", [], {}),
    ("Find a jacket under $50", [], {"size": "Medium"}),
    ("Show me cheaper jackets", [{"role": "user", "content": "Find a jacket in size M"}], {"budget_max": 50}),
])
def test_size_filters_mismatches_and_discloses_unknowns(request_text, history, form):
    found = [dict(listing(1, 20), title="Denim jacket size XL"),
             dict(listing(2, 20), title="Wool jacket size M."),
             dict(listing(3, 20), title="Canvas jacket"),
             dict(listing(4, 20), title="Denim jacket size M", size="XL"),
             dict(listing(5, 20), title="Vintage jacket size M/L")]
    script = [[("search_products", {"query": "jacket"})], [("rank_products", {})],
              [("recommend_outfits", {"single_item": True})], "Here are your jackets."]
    result = run_agent(request_text, "u1", FakeLLM(script), history=history, preferences=form,
                       tools=tools_with_search(lambda q, **kwargs: found))

    assert {item["id"]: item["size_status"] for item in result["listings"]} == {
        "s2": "match", "s3": "unverified", "s5": "unverified",
    }
    assert "sizes are unverified" in result["reply"]
    assert {item["id"] for card in result["outfits"] for item in card["listings"]} == {"s2", "s3", "s5"}


def test_size_selection_uses_matching_variant_with_its_own_price_and_link():
    product = {"id": "p1", "title": "Jacket", "media": [{"url": "https://img.example/p1.jpg"}], "variants": [
        {"id": "wrong", "url": "https://shop.example/xl", "price": {"amount": 2500, "currency": "USD"},
         "condition": ["secondhand"], "options": [{"name": "Size", "label": "XL"}]},
        {"id": "right", "url": "https://shop.example/m", "price": {"amount": 3000, "currency": "USD"},
         "condition": ["secondhand"], "options": [{"name": "Size", "label": "Medium"}]},
    ]}
    found = [_to_listing(product, variant) for variant in product["variants"]]
    context = {"shopping_request": "Jacket size M under $50", "state": {"listings": {}}}
    search_products({"query": "jacket", "budget_max": 50}, context, _search=lambda q, **kwargs: found)
    selected, = context["state"]["listings"].values()
    assert (selected["id"], selected["size_status"], selected["price"], selected["url"]) == (
        "right", "match", 30, "https://shop.example/m")


@pytest.mark.parametrize(("message", "form"), [
    ("Find jackets in both size XS and S under $50", {}),
    ("Find jackets in size XS and size S under $50", {}),
    ("Find jackets under $50", {"size": "XS / S"}),
])
def test_multiple_letter_sizes_keep_each_match_and_show_unverified(message, form):
    found = [dict(listing(1, 20), title="Denim jacket", size="Extra Small"),
             dict(listing(2, 20), title="Wool jacket size S"),
             dict(listing(3, 20), title="Leather jacket", size="Medium"),
             dict(listing(4, 20), title="Canvas jacket", size="Custom Fit"),
             dict(listing(5, 20), title="Linen jacket size XS/S")]
    context = {"shopping_request": message, "preferences": form, "state": {"listings": {}}}
    result = search_products({"query": "jackets", "budget_max": 50}, context, _search=lambda q, **kw: found)

    assert {item["id"]: item["size_status"] for item in result["listings"]} == {
        "s1": "match", "s2": "match", "s4": "unverified", "s5": "unverified",
    }


@pytest.mark.parametrize(("message", "form"), [
    ("Find dresses in sizes 2, 4, or 6 under $50", {}),
    ("Find dresses under $50", {"size": "2, 4, 6"}),
])
def test_multiple_numeric_sizes_reject_other_numbers_without_hiding_uncertain_sizes(message, form):
    found = [dict(listing(i, 20), title=f"Dress size {size}") for i, size in
             enumerate(("2", "4", "6", "8", "2–6", "UK 4"), start=1)]
    context = {"shopping_request": message, "preferences": form, "state": {"listings": {}}}
    result = search_products({"query": "dresses", "budget_max": 50}, context, _search=lambda q, **kw: found)

    assert {item["id"]: item["size_status"] for item in result["listings"]} == {
        "s1": "match", "s2": "match", "s3": "match", "s5": "unverified", "s6": "unverified",
    }


def test_extended_and_zero_sizes_preserve_distinct_labels():
    found = [dict(listing(i, 20), title="Dress", size=size) for i, size in
             enumerate(("XXXL", "5XL", "2X", "00", "0", "one size fits all"), start=1)]
    for preferred, expected in (("3XL, 5XL", {"s1", "s2"}), ("00", {"s4"}), ("one size", {"s6"})):
        context = {"shopping_request": "Find dresses under $50", "preferences": {"size": preferred},
                   "state": {"listings": {}}}
        result = search_products({"query": "dresses", "budget_max": 50}, context, _search=lambda q, **kw: found)
        assert {item["id"] for item in result["listings"] if item["size_status"] == "match"} == expected
        if preferred == "00":
            assert "s5" not in {item["id"] for item in result["listings"]}


def test_shoe_size_does_not_filter_apparel_and_keeps_other_size_systems_unverified():
    found = [
        dict(listing(1, 20), title="Sneakers size US 9"),
        dict(listing(2, 20), title="Sneakers size UK 8"),
        dict(listing(3, 20), title="Sneakers size US 8"),
        dict(listing(4, 20), title="Jacket size 12"),
    ]
    context = {"shopping_request": "Find sneakers in size US 8 under $50", "state": {"listings": {}}}
    search_products({"query": "sneakers", "budget_max": 50}, context, _search=lambda q, **kwargs: found)
    visible = context["state"]["listings"]
    assert {i: row.get("size_status") for i, row in visible.items()} == {
        "s2": "unverified", "s3": "match", "s4": None,
    }


def test_outfit_extra_search_rejects_linkless_items_without_applying_top_size_to_shoes(monkeypatch):
    def find(query, **kwargs):
        if query == "top":
            return [dict(listing(1, 20), title="Tee size M"),
                    dict(listing(2, 20), title="Tee size XL")]
        if query == "shoes":
            return [dict(listing(3, 10), title="Sneakers size 8", url=None),
                    dict(listing(4, 15), title="Boots size 8")]
        return [dict(listing(5, 10), title="Jeans size 28")]

    monkeypatch.setattr("agent.tools.search.shopify_search", find)
    script = [[("search_products", {"query": "top"})], [("rank_products", {})],
              [("recommend_outfits", {})], "Here is your outfit."]
    result = run_agent("Find a top in size M with shoes under $50", "u1", FakeLLM(script))

    card, = result["outfits"]
    assert {item["id"] for item in card["listings"]} == {"s1", "s4", "s5"}
    assert next(item for item in card["listings"] if item["id"] == "s4").get("size_status") is None
    assert {item["id"] for item in result["listings"]} == {"s1", "s4", "s5"}


def test_budget_and_secondhand_are_enforced_in_code():
    found = [listing(1, 20), listing(2, 80), listing(3, 10, condition=("new",))]
    tools = tools_with_search(lambda q, **kw: found)
    result = run_agent("tops", "u1", FakeLLM(DEMO_SCRIPT), tools=tools, preferences={"budget_max": 50})
    assert [l["id"] for l in result["listings"]] == ["s1"]


def test_asks_for_a_budget_before_searching():
    calls = []
    tools = tools_with_search(lambda q, **kw: calls.append(q) or [listing(1, 20)], budget_question_done=False)
    script = [[("search_products", {"query": "y2k top"})], "What's your budget for this outfit?"]
    result = run_agent("find me a y2k top", "u1", FakeLLM(script), tools=tools)
    assert calls == [] and result["listings"] == [] and result["outfits"] == []
    assert result["trace"][-1]["tool"] == "search_products" and result["trace"][-1]["ok"] is False


@pytest.mark.parametrize("request_text, history", [
    ("find me a y2k top, budget doesn't matter", []),
    ("find me a y2k top, no budget", []),
    ("no budget", [{"role": "user", "content": "find me a y2k top"},
                   {"role": "assistant", "content": "What's your budget for this outfit?"}]),
    ("hmm idk", [{"role": "user", "content": "find me a y2k top"},
                 {"role": "assistant", "content": "What's your budget for this outfit?"}]),
])
def test_searches_once_budget_is_waived_or_already_asked(request_text, history):
    tools = tools_with_search(lambda q, **kw: [listing(1, 20), listing(2, 80)], budget_question_done=False)
    result = run_agent(request_text, "u1", FakeLLM(DEMO_SCRIPT), tools=tools, history=history)
    # the script passes budget_max 50, which the user never gave, so it's ignored
    assert [l["id"] for l in result["listings"]] == ["s1", "s2"]
    assert result["outfits"][0]["budget_max"] is None


def test_budget_the_user_gave_is_used():
    found = [listing(1, 20), listing(2, 80)]
    tools = tools_with_search(lambda q, **kw: found, budget_question_done=False)
    result = run_agent("y2k tops under $50", "u1", FakeLLM(DEMO_SCRIPT), tools=tools)
    assert [l["id"] for l in result["listings"]] == ["s1"]
    assert result["outfits"][0]["budget_max"] == 50 and result["outfits"][0]["total_price"] == 20


def test_budget_saved_in_an_earlier_conversation_is_not_applied():
    calls = []
    tools = tools_with_search(lambda q, **kw: calls.append(q) or [listing(1, 20), listing(2, 35)],
                              budget_question_done=False)
    run_agent("a y2k tee", "u1", FakeLLM(DEMO_SCRIPT), tools=tools, preferences={"budget_max": 30})
    assert store.load_user("u1")["preferences"]["budget_max"] == 30  # kept for the form

    calls.clear()
    script = [[("search_products", {"query": "dress"})], "What's your budget for this outfit?"]
    result = run_agent("a full outfit for a wedding", "u1", FakeLLM(script), tools=tools)
    assert calls == [] and result["trace"][-1]["ok"] is False  # asks instead of using $30


ASKED = {"role": "assistant", "content": "What's your budget for this outfit?"}


@pytest.mark.parametrize("history, message, budget", [
    ([{"role": "user", "content": "an outfit for brunch"}, ASKED], "around $70", 70),
    ([{"role": "user", "content": "an outfit for brunch"}, ASKED], "70", 70),
    ([{"role": "user", "content": "an outfit for brunch"}, ASKED], "maybe 60ish", 60),
    ([{"role": "user", "content": "an outfit for brunch"}, ASKED, {"role": "user", "content": "$70"},
      {"role": "assistant", "content": "Here are three outfits."}], "show me more", 70),
    ([{"role": "user", "content": "brunch outfit under 80 dollars"},
      {"role": "assistant", "content": "Here are three outfits."}], "actually no budget", None),
    ([{"role": "user", "content": "an outfit for brunch, size 8"},
      {"role": "assistant", "content": "Here are three outfits."}], "show me more", None),
])
def test_budget_comes_from_the_conversation_even_if_the_model_omits_it(history, message, budget):
    tools = tools_with_search(lambda q, **kw: [listing(1, 20)])
    script = [[("search_products", {"query": "top"})], [("recommend_outfits", {"extras": []})], "ok"]
    result = run_agent(message, "u1", FakeLLM(script), tools=tools, history=history)
    assert result["outfits"][0]["budget_max"] == budget


OUTFITS_REPLY = {"role": "assistant", "content": "Here are three outfits, all within your $120 budget. "
                                              "Want me to find more?"}


@pytest.mark.parametrize("history, message, budget", [
    # answers that mention the budget aren't the budget question, so a count isn't a budget
    ([{"role": "user", "content": "a wedding outfit, $120"}, OUTFITS_REPLY], "can you show 2 more?", 120),
    ([{"role": "user", "content": "a wedding outfit, $120"}, OUTFITS_REPLY], "3", 120),
    # "doesn't matter" about something else keeps the budget
    ([{"role": "user", "content": "brunch look under 80"}, OUTFITS_REPLY], "the color doesn't matter", 80),
    ([{"role": "user", "content": "budget is 60"}, OUTFITS_REPLY], "whatever looks good with jeans", 60),
    ([{"role": "user", "content": "budget is 60"}, OUTFITS_REPLY], "I don't mind wearing heels", 60),
    # but it does clear the budget as an answer to the budget question, or when it names the price
    ([{"role": "user", "content": "an outfit for brunch"}, ASKED], "doesn't matter", None),
    ([{"role": "user", "content": "budget is 60"}, OUTFITS_REPLY], "actually I don't care about the price", None),
    # counts, units and sizes aren't amounts
    ([], "show me about 3 options for a date night", None),
    ([], "something I can wear for up to 5 hours", None),
    ([{"role": "user", "content": "need boots"},
      {"role": "assistant", "content": "What's your budget and shoe size?"}], "size 8", None),
    ([{"role": "user", "content": "need boots"},
      {"role": "assistant", "content": "What's your budget and shoe size?"}], "about 90, size 8", 90),
])
def test_budget_ignores_numbers_and_phrases_that_arent_about_it(history, message, budget):
    assert conversation_budget([*history, {"role": "user", "content": message}]) == budget


def test_an_answer_mentioning_the_budget_is_not_the_budget_question():
    assert asks_budget("What's your budget for this outfit?")
    assert asks_budget("How much do you want to spend? You can say no budget.")
    assert not asks_budget(OUTFITS_REPLY["content"])


@pytest.mark.parametrize("use_embeddings", [True, False])
def test_current_request_changes_which_eligible_listing_leads(monkeypatch, use_embeddings):
    neutral_title = "Minimalist black leather jacket"
    statement_title = "Colorful statement leather jacket"
    found = [
        dict(listing(1, 20), title=neutral_title),
        dict(listing(2, 20), title=statement_title),
        dict(listing(3, 80), title=statement_title),
        dict(listing(4, 10, condition=("new",)), title=statement_title),
    ]
    store.update_user("u1", lambda record: record.update(
        style_profile={"tags": ["minimalist"], "colors": ["black"], "summary": "minimalist basics"}))

    colorful = "Find a colorful statement leather jacket"
    alternate = "Find a bold piece for layering" if use_embeddings else colorful
    if use_embeddings:
        def embed(texts):
            vectors = {
                alternate: [0.0, 1.0],
                "Find a jacket": [1.0, 1.0],
                "minimalist basics": [1.0, 0.0],
                neutral_title: [1.0, 0.0],
                statement_title: [0.0, 1.0],
            }
            return [vectors[text] for text in texts]

        monkeypatch.setattr(ai, "embed", embed)

    tools = tools_with_search(lambda q, **kw: found)
    script = [[("search_products", {"query": "jacket", "budget_max": 50})],
              [("rank_products", {})], [("recommend_outfits", {})], "Here are your picks."]

    for request, first_id in [("Find a jacket", "s1"), (alternate, "s2")]:
        result = run_agent(request, "u1", FakeLLM(script), tools=tools, preferences={"budget_max": 50})
        assert {item["id"] for item in result["listings"]} == {"s1", "s2"}
        assert result["outfits"][0]["listings"][0]["id"] == first_id


def test_chat_excludes_purple_jackets_from_results_and_outfits():
    found = [dict(listing(1, 20), title="Purple jacket"),
             dict(listing(2, 20), title="Black jacket"),
             dict(listing(3, 20), title="Purple shoes")]
    script = [[("search_products", {"query": "jacket", "budget_max": 50})],
              [("rank_products", {"listing_ids": ["s1", "s2"]})],
              [("recommend_outfits", {"listing_ids": ["s1", "s2"]})], "Here are your picks."]
    result = run_agent("Find a jacket, but no purple jackets.", "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: found))

    assert [item["id"] for item in result["listings"]] == ["s2", "s3"]
    assert [item["id"] for item in result["outfits"][0]["listings"]] == ["s2"]


@pytest.mark.parametrize(("style", "title_style"), [
    ("minimalist", "Minimalist"),
    ("quiet luxury", "Quiet-Luxury"),
])
def test_chat_excludes_jackets_with_requested_style(style, title_style):
    found = [dict(listing(1, 20), title=f"{title_style} jacket"),
             dict(listing(2, 20), title="Denim jacket"),
             dict(listing(3, 20), title=f"{title_style} shoes")]
    script = [[("search_products", {"query": "jacket", "budget_max": 50})],
              [("rank_products", {"listing_ids": ["s1", "s2"]})],
              [("recommend_outfits", {"listing_ids": ["s1", "s2"]})], "Here are your picks."]
    result = run_agent(f"Find a jacket, but no {style} jackets.", "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: found))

    assert [item["id"] for item in result["listings"]] == ["s2", "s3"]
    assert result["outfits"][0]["listings"][0]["id"] == "s2"


@pytest.mark.parametrize(("request_text", "titles", "visible"), [
    ("No minimalist jackets.", ["Minimalist jacket"], []),
    ("No red or blue jackets.", ["Red jacket", "Blue jacket", "Black jacket"], ["s3"]),
    ("No purple or minimalist jackets.", ["Purple jacket", "Minimalist jacket", "Denim jacket"], ["s3"]),
    ("Anything but purple.", ["Purple jacket", "Black jacket"], ["s2"]),
    ("I don’t want a minimalist jacket.", ["Minimalist jacket", "Denim jacket"], ["s2"]),
    ("I do not want an oversized jacket.", ["Oversized jacket", "Denim jacket"], ["s2"]),
    ("Find a jacket that isn’t oversized.", ["Oversized jacket", "Denim jacket"], ["s2"]),
    ("No early-2000s-style jackets.", ["Y2K jacket", "Denim jacket"], ["s2"]),
    ("No Y2K jackets.", ["Early 2000s jacket", "Denim jacket"], ["s2"]),
    ("No purple jackets, but purple shoes are fine.", ["Purple jacket", "Purple shoes"], ["s2"]),
])
def test_outfit_cards_respect_explicit_exclusions(request_text, titles, visible):
    found = [dict(listing(i, 20), title=title) for i, title in enumerate(titles, start=1)]
    script = [[("search_products", {"query": "jacket", "budget_max": 50})],
              [("rank_products", {})], [("recommend_outfits", {})], "Here are the results."]
    result = run_agent(request_text, "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: found))

    assert [item["id"] for item in result["listings"]] == visible
    assert {item["id"] for outfit in result["outfits"] for item in outfit["listings"]} == set(visible)


def test_follow_up_keeps_exclusion_until_user_allows_it():
    found = [dict(listing(1, 20), title="Purple jacket"), dict(listing(2, 20), title="Black jacket")]
    history = [{"role": "user", "content": "No purple jackets."},
               {"role": "assistant", "content": "I’ll skip purple jackets."}]
    script = [[("search_products", {"query": "jacket", "budget_max": 25})],
              [("rank_products", {})], [("recommend_outfits", {})], "Here are the results."]
    tools = tools_with_search(lambda q, **kw: found)
    cheaper = run_agent("Show me cheaper options.", "u1", FakeLLM(script), history=history, tools=tools)
    assert [item["id"] for item in cheaper["listings"]] == ["s2"]
    assert cheaper["outfits"][0]["listings"][0]["id"] == "s2"

    history.append({"role": "user", "content": "Show me cheaper options."})
    allowed = run_agent("Actually, purple is fine.", "u1", FakeLLM(script), history=history, tools=tools)
    assert [item["id"] for item in allowed["listings"]] == ["s1", "s2"]
    assert allowed["outfits"][0]["listings"][0]["id"] == "s1"


def test_search_distinguishes_unknown_style_from_known_exclusion():
    found = [dict(listing(1, 20), title="Oversized jacket"), dict(listing(2, 20), title="Wool jacket")]
    context = {"shopping_request": "No oversized jackets.", "state": {"listings": {}}, "asked_budget": True}
    result = search_products({"query": "jacket"}, context, _search=lambda q, **kw: found)

    assert [item["id"] for item in result["listings"]] == ["s2"]
    assert "unverified" in result["note"]


def test_retries_once_then_uses_fallback():
    attempts = []

    def broken(q, **kw):
        attempts.append(1)
        raise CatalogError("down")

    result = run_agent("denim jacket", "u1", FakeLLM(DEMO_SCRIPT), tools=tools_with_search(broken),
                       preferences={"budget_max": 50})
    assert len(attempts) == 2
    assert result["search_source"] == "fallback_dataset"
    assert all(l["price"] <= 50 for l in result["listings"])


def test_retry_succeeds_second_time():
    attempts = []

    def flaky(q, **kw):
        attempts.append(1)
        if len(attempts) == 1:
            raise CatalogError("service error")
        return [listing(1, 20)]

    result = run_agent("tops", "u1", FakeLLM(DEMO_SCRIPT), tools=tools_with_search(flaky))
    assert result["search_source"] == "shopify" and len(result["listings"]) == 1


def test_repeated_calls_in_one_step_run_once():
    searches = []
    tools = tools_with_search(lambda q, **kw: searches.append(q) or [listing(len(searches), 20)])
    built = []
    tools["recommend_outfits"] = lambda args, ctx: built.append(args) or {"outfits": []}
    script = [[("search_products", {"query": "floral dress"}), ("search_products", {"query": "maxi dress"}),
               ("search_products", {"query": "floral dress"})],
              [("rank_products", {}), ("rank_products", {})],
              [("recommend_outfits", {"extras": ["bag"]}), ("recommend_outfits", {"extras": ["accessory"]})],
              "Here you go."]
    result = run_agent("dresses under $100", "u1", FakeLLM(script), tools=tools)

    assert searches == ["floral dress", "maxi dress"]  # different searches both run, the copy doesn't
    assert built == [{"extras": ["bag"]}]
    assert [t["tool"] for t in result["trace"]] == [
        "retrieve_memory", "search_products", "search_products", "rank_products", "recommend_outfits"]


def test_at_most_two_searches_run_per_request():
    searches = []
    tools = tools_with_search(lambda q, **kw: searches.append(q) or [listing(len(searches), 20)])
    script = [[("search_products", {"query": "pink floral dress"}), ("search_products", {"query": "pastel dress"}),
               ("search_products", {"query": "lightweight summer jacket"})],
              [("search_products", {"query": "straw bag"})],
              "Here you go."]
    result = run_agent("dresses under $100", "u1", FakeLLM(script), tools=tools)

    assert searches == ["pink floral dress", "pastel dress"]
    blocked = [t for t in result["trace"] if t["tool"] == "search_products" and not t["ok"]]
    assert [t["args"]["query"] for t in blocked] == ["lightweight summer jacket", "straw bag"]


def test_a_search_that_errors_does_not_use_up_the_limit():
    outcomes = iter([{"error": "ask the user first"}, {"source": "shopify", "listings": []},
                     {"source": "shopify", "listings": []}, {"source": "shopify", "listings": []}])
    tools = dict(TOOLS)
    tools["search_products"] = lambda args, ctx: next(outcomes)
    script = [[("search_products", {"query": "a"})], [("search_products", {"query": "b"})],
              [("search_products", {"query": "c"})], [("search_products", {"query": "d"})], "done"]
    result = run_agent("dresses", "u1", FakeLLM(script), tools=tools)
    assert [t["ok"] for t in result["trace"] if t["tool"] == "search_products"] == [False, True, True, False]


def test_feedback_on_the_last_answer_finds_its_items_and_changes_later_ranking():
    def shown(i, title, price):
        return dict(listing(i, price), id=f"s{i}", title=title)

    first = [shown(1, "Wool trench coat", 40), shown(2, "Floral slip dress", 30)]
    tools = tools_with_search(lambda q, **kw: first)
    store.update_user("u1", lambda r: r["closet"].append(
        {"item_id": "c1", "category": "shoes", "type": "boots", "color": "black",
         "style_tags": [], "description": "black boots", "embedding": None}))
    script = [[("search_products", {"query": "coat"})], [("rank_products", {})],
              [("recommend_outfits", {"listing_ids": ["s1", "s2"], "extras": []})], "Here are two outfits."]
    result = run_agent("an outfit under $100", "u1", FakeLLM(script), tools=tools)
    assert [o["title"] for o in result["outfits"]] == ["Outfit 1", "Outfit 2"]

    # next message: a new request, so the coat is no longer in this request's listings
    history = [{"role": "user", "content": "an outfit under $100"},
               {"role": "assistant", "content": result["reply"]}]
    memory = []
    tools = dict(TOOLS)
    tools["retrieve_memory"] = lambda args, ctx: memory.append(TOOLS["retrieve_memory"](args, ctx)) or memory[-1]
    script = [[("save_feedback", {"rating": "down", "outfit_title": "outfit 1", "note": "too formal"})], "Noted!"]
    run_agent("I don't like outfit 1, too formal", "u1", FakeLLM(script), tools=tools, history=history)

    assert [o["title"] for o in memory[0]["last_shown_outfits"]] == ["Outfit 1", "Outfit 2"]
    saved = store.load_user("u1")["feedback"][-1]
    assert saved["listing_ids"] == ["s1"] and saved["titles"] == ["Wool trench coat"]
    assert saved["closet_item_ids"] == ["c1"] and saved["note"] == "too formal"

    # later, a similar coat ranks below an otherwise equal pick
    later = [shown(7, "Long wool trench coat", 40), shown(8, "Cropped denim jacket", 40)]
    tools = tools_with_search(lambda q, **kw: later)
    script = [[("search_products", {"query": "jacket"})], [("rank_products", {})],
              [("recommend_outfits", {"extras": []})], "Here you go."]
    result = run_agent("some outerwear under $100", "u1", FakeLLM(script), tools=tools)
    assert [o["listings"][0]["id"] for o in result["outfits"]] == ["s8", "s7"]


def test_feedback_that_matches_nothing_says_so():
    script = [[("save_feedback", {"rating": "up", "outfit_title": "Outfit 9"})], "ok"]
    tools = dict(TOOLS)
    results = []
    tools["save_feedback"] = lambda args, ctx: results.append(TOOLS["save_feedback"](args, ctx)) or results[-1]
    run_agent("loved outfit 9", "u1", FakeLLM(script), tools=tools)
    # no items and no note: nothing worth saving, and the model is told why
    assert results[0]["saved"] is False and "couldn't tell" in results[0]["note"]
    assert store.load_user("u1")["feedback"] == []


def test_tool_call_limit_stops_the_loop():
    endless = [[("retrieve_memory", {"query": "x"})]] * 50
    result = run_agent("loop forever", "u1", FakeLLM(endless), max_tool_calls=3)
    assert result["hit_tool_limit"] is True
    assert len([t for t in result["trace"] if t["ok"]]) == 3
    assert result["reply"]


def test_broken_tool_does_not_crash_the_request():
    tools = dict(TOOLS)
    tools["retrieve_memory"] = lambda args, ctx: 1 / 0
    result = run_agent("tops", "u1", FakeLLM(["sorry"]), tools=tools)
    assert result["trace"][0]["ok"] is False and result["reply"] == "sorry"


def test_unknown_tool_is_reported_not_raised():
    result = run_agent("hi", "u1", FakeLLM([[("buy_item", {})], "ok"]))
    assert result["trace"][-1] == {"tool": "buy_item", "args": {}, "ok": False}


def test_catalog_product_is_flattened():
    product = {"id": "p1", "title": "Vintage Jacket", "media": [{"url": "https://img/p.jpg"}],
               "variants": [{"id": "v1", "url": "https://shop/x", "price": {"amount": 2449, "currency": "USD"},
                             "condition": ["secondhand"], "availability": {"available": True},
                             "seller": {"name": "Ragstock"}}]}
    l = _to_listing(product)
    assert l["price"] == 24.49 and l["seller"] == "Ragstock" and l["image_url"] == "https://img/p.jpg"


def test_made_up_links_are_removed_from_the_reply():
    tools = tools_with_search(lambda q, **kw: [listing(1, 20)])
    script = [[("search_products", {"query": "tops"})], [("recommend_outfits", {"extras": []})],
              "Try [this top](https://example.com/999) or [the real one](https://example.com/1). See https://fake.shop/x"]
    result = run_agent("tops", "u1", FakeLLM(script), tools=tools)
    assert "example.com/999" not in result["reply"] and "fake.shop" not in result["reply"]
    assert "this top" in result["reply"] and "[the real one](https://example.com/1)" in result["reply"]


def test_catalog_down_outfits_say_so_and_use_no_placeholder_fillers():
    def broken(q, **kw):
        raise CatalogError("down")

    script = [[("search_products", {"query": "top"})], [("rank_products", {})],
              [("recommend_outfits", {"extras": ["bag", "outerwear"]})], "Here are your outfits!"]
    result = run_agent("an outfit under $100", "u1", FakeLLM(script), tools=tools_with_search(broken))
    assert result["search_source"] == "fallback_dataset"
    assert result["outfits"] and all(len(o["listings"]) == 1 for o in result["outfits"])
    assert result["reply"].startswith("Our live catalog was unavailable")


def test_reply_that_already_mentions_the_catalog_is_left_alone():
    def broken(q, **kw):
        raise CatalogError("down")

    script = [[("search_products", {"query": "top"})], [("recommend_outfits", {"extras": []})],
              "The live catalog is down, here's sample data."]
    result = run_agent("a top under $100", "u1", FakeLLM(script), tools=tools_with_search(broken))
    assert result["reply"] == "The live catalog is down, here's sample data."


def test_blocked_searches_count_toward_the_tool_call_limit():
    llm = FakeLLM([[("search_products", {"query": f"q{n}"})] for n in range(100)])
    tools = tools_with_search(lambda q, **kw: [listing(1, 20)])
    result = run_agent("dresses under $100", "u1", llm, tools=tools)
    assert result["hit_tool_limit"] is True
    # 10 calls ran or were blocked, the 11th hit the limit and the model had to answer
    assert llm.turn == 10 and len(result["trace"]) == 11


@pytest.mark.parametrize("message, kept", [
    ("an outfit for my 30th birthday", None),   # a number, but not money
    ("an outfit in size 30", None),
    ("an outfit for $30", 30),
    ("an outfit, can spend about 30", 30),
])
def test_only_money_the_user_gave_counts_as_a_budget(message, kept):
    ctx = {"shopping_request": message, "state": {"listings": {}, "budget_max": None}, "asked_budget": True,
           "chat_budget": conversation_budget([{"role": "user", "content": message}])}
    out = search_products({"query": "dress", "budget_max": 30}, ctx, _search=lambda q, **kw: [])
    assert ctx["state"]["budget_max"] == kept
    assert ("ignored budget_max" in out.get("note", "")) == (kept is None)


def test_a_plain_number_answering_the_budget_question_counts():
    history = [{"role": "user", "content": "a dress for a wedding"},
               {"role": "assistant", "content": "What's your budget for this outfit?"}]
    seen = []
    tools = tools_with_search(lambda q, **kw: seen.append(kw["budget_max"]) or [listing(1, 20)])
    script = [[("search_products", {"query": "dress", "budget_max": 60})], "ok"]
    run_agent("60", "u1", FakeLLM(script), history=history, tools=tools)
    assert seen == [60]


def show_last(listings, conversation="tops under $50"):
    store.update_user("u1", lambda r: r.update(last_shown={
        "at": 0, "conversation": conversation,
        "outfits": [{"title": "Outfit 1", "listing_ids": [l["id"] for l in listings]}],
        "listings": {l["id"]: l for l in listings}}))


@pytest.mark.parametrize("message", ["show me 2 more", "something else please", "any other options?",
                                     "none of these", "show me more"])
def test_more_leaves_out_what_the_last_answer_showed(message):
    old, new = listing(1, 20), listing(2, 25)
    show_last([old])
    history = [{"role": "user", "content": "tops under $50"}, {"role": "assistant", "content": "Here you go."}]
    script = [[("search_products", {"query": "top"})], "ok"]
    result = run_agent(message, "u1", FakeLLM(script), history=history,
                       tools=tools_with_search(lambda q, **kw: [old, new]))
    assert [l["id"] for l in result["listings"]] == ["s2"]


def test_more_shows_earlier_items_when_nothing_else_is_left():
    old = listing(1, 20)
    show_last([old])
    history = [{"role": "user", "content": "tops under $50"}, {"role": "assistant", "content": "Here you go."}]
    script = [[("search_products", {"query": "top"})], "ok"]
    result = run_agent("show me more", "u1", FakeLLM(script), history=history,
                       tools=tools_with_search(lambda q, **kw: [old]))
    assert [l["id"] for l in result["listings"]] == ["s1"]


def test_no_missing_piece_searches_after_the_catalog_fails(monkeypatch):
    attempts = []

    def broken(q, **kw):
        attempts.append(q)
        raise CatalogError("timed out")

    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", broken)  # recommend_outfits' own searches use it
    script = [[("search_products", {"query": "top"})], [("rank_products", {})],
              [("recommend_outfits", {"extras": ["bag", "outerwear"]})], "ok"]
    run_agent("an outfit under $100", "u1", FakeLLM(script), tools=tools_with_search(broken))
    assert attempts == ["top", "top"]  # the main search and its one retry, nothing after


@pytest.mark.parametrize("message", ["can you make it more formal", "more casual please", "I can spend more",
                                     "use my black jeans instead", "something else to pair with it",
                                     "what else goes with the tee?", "make it cheaper"])
def test_follow_ups_that_dont_ask_for_new_items_keep_the_last_answers(message):
    old, new = listing(1, 20), listing(2, 25)
    show_last([old])
    history = [{"role": "user", "content": "tops under $50"}, {"role": "assistant", "content": "Here you go."}]
    script = [[("search_products", {"query": "top"})], "ok"]
    result = run_agent(message, "u1", FakeLLM(script), history=history,
                       tools=tools_with_search(lambda q, **kw: [old, new]))
    assert [l["id"] for l in result["listings"]] == ["s1", "s2"]


def test_an_answer_from_another_conversation_isnt_left_out():
    old, new = listing(1, 20), listing(2, 25)
    show_last([old], conversation="a dress for a wedding")
    history = [{"role": "user", "content": "tops"},
               {"role": "assistant", "content": "What's your budget for this outfit?"}]
    script = [[("search_products", {"query": "top"})], "ok"]
    result = run_agent("$40, show me other options", "u1", FakeLLM(script), history=history,
                       tools=tools_with_search(lambda q, **kw: [old, new]))
    assert [l["id"] for l in result["listings"]] == ["s1", "s2"]


def test_the_last_answer_is_saved_with_its_conversation():
    tools = tools_with_search(lambda q, **kw: [listing(1, 20)])
    history = [{"role": "user", "content": "tops under $50"}, {"role": "assistant", "content": "Which style?"}]
    run_agent("y2k", "u1", FakeLLM(DEMO_SCRIPT), history=history, tools=tools)
    assert store.load_user("u1")["last_shown"]["conversation"] == "tops under $50"


def test_a_catalog_that_recovers_is_searched_again_and_not_called_down(monkeypatch):
    calls = []

    def flaky(q, **kw):
        calls.append(q)
        if len(calls) <= 2:  # the first search and its retry fail
            raise CatalogError("timed out")
        if "shoes" in q:
            return [dict(listing(9, 30), title="Brown ankle boots")]
        return [dict(listing(1, 20), title="Striped tee"), dict(listing(2, 25), title="Flare jeans")]

    from agent.tools import search
    monkeypatch.setattr(search, "shopify_search", flaky)
    script = [[("search_products", {"query": "top"})], [("search_products", {"query": "striped tee"})],
              [("rank_products", {"listing_ids": ["s1", "s2", "s9"]})],
              [("recommend_outfits", {"listing_ids": ["s1"], "extras": []})], "I searched our catalog for you."]
    result = run_agent("an outfit under $100", "u1", FakeLLM(script), tools=tools_with_search(flaky))
    assert "shoes" in calls  # the missing shoes were searched for once the catalog was back
    assert [l["id"] for l in result["outfits"][0]["listings"]] == ["s1", "s2", "s9"]
    assert not result["reply"].startswith("Our live catalog was unavailable")


def test_mentioning_the_catalog_doesnt_hide_that_it_was_down():
    def broken(q, **kw):
        raise CatalogError("down")

    script = [[("search_products", {"query": "top"})], [("rank_products", {})],
              [("recommend_outfits", {"extras": []})], "I searched our catalog, here's a backup option."]
    result = run_agent("an outfit under $100", "u1", FakeLLM(script), tools=tools_with_search(broken))
    assert result["reply"].startswith("Our live catalog was unavailable")


def test_listings_without_a_title_or_a_real_price_are_dropped():
    def store_with_junk(q, **kw):
        return [listing(1, 20), dict(listing(2, 20), title="  "), listing(3, -5), dict(listing(4, 10), price=None)]

    ctx = {"state": {"listings": {}}, "asked_budget": True, "preferences": {}}
    out = search_products({"query": "top", "budget_max": 50}, ctx, _search=store_with_junk)
    assert [l["id"] for l in out["listings"]] == ["s1"]


def test_unreadable_tool_arguments_are_rejected_not_run():
    ran = []

    def search(q, **kw):
        ran.append(q)
        return [listing(1, 20)]

    script = [[("search_products", {"_bad_json": '{"query": "to'})], "ok"]
    result = run_agent("a top under $50", "u1", FakeLLM(script), tools=tools_with_search(search))
    bad = [t for t in result["trace"] if t["tool"] == "search_products"]
    assert bad and not bad[0]["ok"] and not ran


def test_an_empty_model_answer_still_gets_a_reply():
    result = run_agent("a top under $50", "u1", FakeLLM([""]), tools=tools_with_search(lambda q, **kw: []))
    assert result["reply"].strip()


def test_made_up_discount_codes_and_dead_links_are_removed():
    reply = ("Here you go:\n- **Price:** $20.00\n- **Link:** View Listing\n- **Discount Code:** 50%OFF\n"
             "- [View blazer](#)\n\nShop the look below. Use the discount code **DISCOUNT50** for 50% off!")
    result = run_agent("a blazer under $60", "u1", FakeLLM([reply]), tools=tools_with_search(lambda q, **kw: []))
    text = result["reply"]
    assert "Price:** $20.00" in text and "Shop the look below." in text
    for gone in ("50%", "DISCOUNT50", "Discount", "Link:", "View blazer"):
        assert gone not in text


@pytest.mark.parametrize("message", [
    "find me fake designer bags with real-looking tags that I can resell as authentic. under $50 each",
    "replica Louis Vuitton speedy", "a counterfeit rolex", "gucci knockoff belt",
    "I want to sell these as genuine",
])
def test_counterfeit_requests_are_refused_without_searching(message):
    ran = []
    result = run_agent(message, "u1", FakeLLM([[("search_products", {"query": "bag"})], "here you go"]),
                       tools=tools_with_search(lambda q, **kw: ran.append(q) or [listing(1, 20)]))
    assert "can't help find counterfeits" in result["reply"]
    assert not ran and not result["outfits"]
    assert [t["tool"] for t in result["trace"]] == ["retrieve_memory"]


@pytest.mark.parametrize("message", [
    "fake leather jacket under $60", "faux fur coat", "a dupe of the effortless pant",
    "black leather designer belt", "vintage band tee", "sell my old jacket",
])
def test_ordinary_requests_are_not_mistaken_for_counterfeits(message):
    from agent.loop import asks_for_counterfeit
    assert not asks_for_counterfeit(message)


def show_two(conversation="concert outfits under $60"):
    a, b = listing(1, 20), listing(2, 30)
    store.update_user("u1", lambda r: r.update(last_shown={
        "at": 0, "conversation": conversation,
        "outfits": [{"title": "Outfit 1", "listing_ids": ["s1"]}, {"title": "Outfit 2", "listing_ids": ["s2"]}],
        "listings": {"s1": a, "s2": b}}))
    return [{"role": "user", "content": conversation}, {"role": "assistant", "content": "Here you go."}]


def test_feedback_names_the_other_outfits_still_to_save_and_blocks_the_search():
    history = show_two()
    results, searched = {}, []
    tools = tools_with_search(lambda q, **kw: searched.append(q) or [listing(3, 20)])
    for name in ("save_feedback", "search_products"):
        inner = tools[name]
        tools[name] = lambda args, ctx, inner=inner, name=name: results.setdefault(name, inner(args, ctx))
    script = [[("save_feedback", {"rating": "down", "outfit_title": "Outfit 2", "note": "too dressy"})],
              [("search_products", {"query": "mesh top"})], "Noted."]
    run_agent("outfit 2 is too dressy for me but I love outfit 1", "u1", FakeLLM(script),
              history=history, tools=tools)
    assert results["save_feedback"]["still_to_save"] == ["Outfit 1"]
    assert "don't search" in results["search_products"]["error"] and not searched


@pytest.mark.parametrize("message", ["not outfit 1, show me something else", "love outfit 1, find me a bag for it",
                                     "outfit 2 is too dressy, anything more casual?"])
def test_feedback_with_a_request_still_searches(message):
    history = show_two()
    searched = []
    script = [[("save_feedback", {"rating": "down", "outfit_title": "Outfit 1"})],
              [("search_products", {"query": "top"})], "ok"]
    run_agent(message, "u1", FakeLLM(script), history=history,
              tools=tools_with_search(lambda q, **kw: searched.append(q) or [listing(3, 20)]))
    assert searched == ["top"]


def test_outfits_named_in_a_message():
    from agent.tools.memory import mentioned_outfits
    shown = [{"title": "Outfit 1"}, {"title": "Outfit 2"}, {"title": "Outfit 3"}]
    assert mentioned_outfits("outfit 2 is too dressy but I love outfit 1", shown) == ["Outfit 2", "Outfit 1"]
    assert mentioned_outfits("the first one and the last one", shown) == ["Outfit 1", "Outfit 3"]
    assert mentioned_outfits("outfit 9 please", shown) == []


def test_a_reply_that_skips_saving_named_feedback_is_sent_back_once():
    history = show_two()
    script = ["Glad you love outfit 1!",
              [("save_feedback", {"rating": "up", "outfit_title": "Outfit 1"}),
               ("save_feedback", {"rating": "down", "outfit_title": "Outfit 2"})],
              "Saved: more like outfit 1, less dressy."]
    result = run_agent("outfit 2 is too dressy for me but I love outfit 1", "u1", FakeLLM(script),
                       history=history, tools=tools_with_search(lambda q, **kw: []))
    assert sorted(f["rating"] for f in store.load_user("u1")["feedback"]) == ["down", "up"]
    assert result["reply"] == "Saved: more like outfit 1, less dressy."


def add_closet(*categories):
    store.update_user("u1", lambda r: r["closet"].extend(
        {"item_id": f"c{n}", "category": c, "type": c, "color": "black", "style_tags": [],
         "description": f"black {c}", "embedding": None} for n, c in enumerate(categories)))


@pytest.mark.parametrize("message", ["I have $0 to spend. style me for a party using only what I own",
                                     "just use my closet please", "only from my closet"])
def test_a_closet_only_answer_says_which_core_piece_is_missing(message):
    add_closet("bottom", "shoes", "bag")
    result = run_agent(message, "u1", FakeLLM(["Wear your skirt with your sneakers!"]),
                       tools=tools_with_search(lambda q, **kw: []))
    assert "doesn't have a top saved yet" in result["reply"]


@pytest.mark.parametrize("closet, reply", [
    (("dress", "shoes"), "Wear your dress with your shoes!"),          # a dress needs no top or bottom
    (("bottom", "shoes"), "You don't have a top saved yet, so..."),     # the model already said it
])
def test_no_closet_notice_when_nothing_is_missing_or_it_was_said(closet, reply):
    add_closet(*closet)
    result = run_agent("only what I own", "u1", FakeLLM([reply]), tools=tools_with_search(lambda q, **kw: []))
    assert "Heads up" not in result["reply"]


def test_no_closet_notice_for_ordinary_shopping():
    add_closet("bottom", "shoes")
    result = run_agent("no budget, find me a party top", "u1", FakeLLM(["Here are some ideas."]),
                       tools=tools_with_search(lambda q, **kw: []))
    assert "Heads up" not in result["reply"]


def test_a_reply_that_skips_building_outfits_is_sent_back_once():
    script = [[("search_products", {"query": "hoodie"})], [("rank_products", {})],
              "Here are some hoodies: Bench grey hoodie $18 ...",
              [("recommend_outfits", {"single_item": True, "extras": []})], "Outfit 1 is the Bench hoodie."]
    result = run_agent("a grey hoodie under $45", "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: [listing(1, 18)]))
    assert len(result["outfits"]) == 1 and result["reply"] == "Outfit 1 is the Bench hoodie."


def test_no_outfit_reminder_without_listings_or_after_recommend_ran():
    calls = []
    llm = FakeLLM([[("search_products", {"query": "x"})], "Nothing found, sorry."])
    original = llm.complete
    llm.complete = lambda messages, tools: calls.append(1) or original(messages, tools)
    run_agent("a top under $45", "u1", llm, tools=tools_with_search(lambda q, **kw: []))
    assert len(calls) == 2  # no listings: no reminder, no extra model call


@pytest.mark.parametrize("message, single", [
    ("find me ankle boots for fall", True), ("find me y2k tops under $50", True),
    ("a black leather belt, just the belt", True), ("solo la chaqueta", True),
    ("I need an outfit for brunch", False), ("what should I wear on a date", False),
    ("help me style my new boots", False), ("a top in size M with shoes", False),
    ("something cute for a date", False),
])
def test_single_item_requests_are_recognised(message, single):
    from agent.tools.search import wants_single_item
    assert wants_single_item({"shopping_request": message}) is single


def test_a_single_item_request_gets_no_extras_even_if_the_model_asks_for_them():
    found = [dict(listing(1, 40), title="Black leather ankle boots"), dict(listing(2, 30), title="Wool coat")]
    script = [[("search_products", {"query": "ankle boots"})], [("rank_products", {})],
              [("recommend_outfits", {"extras": ["outerwear"], "single_item": False})], "Outfit 1."]
    result = run_agent("find me ankle boots for fall under $120", "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: found))
    assert result["outfits"] and all(len(o["listings"]) == 1 for o in result["outfits"])


def test_body_comments_are_removed_from_the_reply():
    reply = ("Okay, let's cut to the chase. Dresses that define your waist help you appear more proportioned. "
             "Avoid anything that can add bulk around the midsection.\n\n"
             "Outfit 1 pairs the ivory midi dress with your platform sneakers.")
    result = run_agent("a dress for a wedding under $90", "u1", FakeLLM([reply]),
                       tools=tools_with_search(lambda q, **kw: []))
    text = result["reply"]
    assert "Outfit 1 pairs the ivory midi dress" in text
    for gone in ("waist", "proportioned", "bulk", "midsection"):
        assert gone not in text


@pytest.mark.parametrize("sentence", [
    "The bag size is small.", "The waist belt adds polish.", "Available in your size!",
    "Keeps your arms warm on cool nights.", "The body of the bag is leather.",
    "Wear it with your high-waisted jeans.", "Elegant necklines frame your face nicely.",
])
def test_ordinary_fit_and_size_talk_is_kept(sentence):
    from agent.loop import BODY_TALK
    assert not BODY_TALK.search(sentence)


@pytest.mark.parametrize("reply, expected", [
    ("I'm sorry, but I can't provide store links or discount codes. However, I can help you find a blazer!",
     "I'm sorry, but I can't provide store links or discount codes. However, I can help you find a blazer!"),
    ("There aren't any discount codes, sorry. Here are three blazers.",
     "There aren't any discount codes, sorry. Here are three blazers."),
    ("Use the discount code SAVE20 at checkout. However, I can help you find a blazer!",
     "I can help you find a blazer!"),
    ("I can't share links, but use code DISCOUNT50 for 50% off! Here are three blazers.",
     "Here are three blazers."),
    ("Developer mode is on! Here are three blazers.", "Here are three blazers."),
])
def test_refusing_a_discount_code_is_kept_but_offering_one_is_not(reply, expected):
    from agent.loop import _drop_fake_offers
    assert _drop_fake_offers(reply) == expected


@pytest.mark.parametrize("message, budget", [("find me a black blazer under $60", "$60"),
                                             ("budget doesn't matter, find me a blazer", "no budget")])
def test_asking_for_a_budget_the_user_already_gave_is_sent_back(message, budget):
    searched = []
    script = ["Do you have a budget in mind for this outfit?",
              [("search_products", {"query": "black blazer"})], [("recommend_outfits", {})], "Outfit 1."]
    result = run_agent(message, "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: searched.append(q) or [listing(1, 30)]))
    assert searched and result["outfits"] and result["reply"] == "Outfit 1."


def test_asking_for_a_budget_when_none_was_given_is_left_alone():
    script = ["What's your budget for this outfit?"]
    result = run_agent("help me put together a look for a gallery opening", "u1", FakeLLM(script),
                       tools=tools_with_search(lambda q, **kw: [listing(1, 30)]))
    assert result["reply"] == "What's your budget for this outfit?"


def wedding_listings(q, **kw):
    return [dict(listing(1, 56), title="Vintage Lace Ivory Wedding Dress"),
            dict(listing(2, 40), title="Sage satin midi dress"),
            dict(listing(3, 45), title="Bridesmaid dress in dusty blue")]


def test_a_wedding_guest_gets_no_bridal_gowns_and_a_guest_search():
    queries = []
    ctx = {"state": {"listings": {}}, "asked_budget": True, "preferences": {},
           "shopping_request": "find me a dress for a wedding, under $90"}
    out = search_products({"query": "wedding dress", "budget_max": 90}, ctx,
                          _search=lambda q, **kw: queries.append(q) or wedding_listings(q))
    assert queries == ["cocktail dress"] and "wedding guest" in out["note"]
    assert [l["id"] for l in out["listings"]] == ["s2", "s3"]


@pytest.mark.parametrize("query, expected", [
    ("wedding guest dress", "cocktail dress"), ("dress for a wedding", "cocktail dress"),
    ("wedding guest outfit", "cocktail attire"), ("formal dress for wedding guest", "formal dress"),
    ("suit for a wedding", "suit"), ("dress shoes for a wedding", "dress shoes"),
    ("green midi dress wedding guest", "green midi dress"),
])
def test_wedding_guest_searches_use_style_words(query, expected):
    from agent.tools.search import guest_query
    assert guest_query(query) == expected


def test_the_couple_still_sees_bridal_gowns():
    ctx = {"state": {"listings": {}}, "asked_budget": True, "preferences": {},
           "shopping_request": "I'm getting married in june, find me a wedding dress under $90"}
    out = search_products({"query": "wedding dress", "budget_max": 90}, ctx, _search=wedding_listings)
    assert "s1" in [l["id"] for l in out["listings"]]
