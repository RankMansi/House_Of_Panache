from agent import run_agent
from agent.llm import DEMO_SCRIPT, FakeLLM
from agent.tools import TOOLS
from agent.tools.search import search_products
from agent.tools.shopify import CatalogError, _to_listing


def listing(i, price, condition=("secondhand",)):
    return {"id": f"s{i}", "title": f"y2k top {i}", "price": price, "currency": "USD",
            "image_url": None, "url": f"https://example.com/{i}", "seller": "shop",
            "condition": list(condition), "available": True, "source": "shopify"}


def tools_with_search(fake_search):
    tools = dict(TOOLS)
    tools["search_products"] = lambda args, ctx: search_products(args, ctx, _search=fake_search)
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


def test_budget_and_secondhand_are_enforced_in_code():
    found = [listing(1, 20), listing(2, 80), listing(3, 10, condition=("new",))]
    tools = tools_with_search(lambda q, **kw: found)
    result = run_agent("tops", "u1", FakeLLM(DEMO_SCRIPT), tools=tools)
    assert [l["id"] for l in result["listings"]] == ["s1"]


def test_retries_once_then_uses_fallback():
    attempts = []

    def broken(q, **kw):
        attempts.append(1)
        raise CatalogError("down")

    result = run_agent("denim jacket", "u1", FakeLLM(DEMO_SCRIPT), tools=tools_with_search(broken))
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
    script = [[("search_products", {"query": "tops"})],
              "Try [this top](https://example.com/999) or [the real one](https://example.com/1). See https://fake.shop/x"]
    result = run_agent("tops", "u1", FakeLLM(script), tools=tools)
    assert "example.com/999" not in result["reply"] and "fake.shop" not in result["reply"]
    assert "this top" in result["reply"] and "[the real one](https://example.com/1)" in result["reply"]
