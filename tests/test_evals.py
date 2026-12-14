"""The evaluators themselves need to be right, or the scores mean nothing."""
import json

from evals import run_evals
from evals.checks import run_checks
from evals.judges import parse_judgment, run_judges, view_for_judge


def listing(i, price, title="y2k baby tee", source="shopify"):
    return {"id": f"l{i}", "title": title, "price": price, "url": f"https://shop.com/{i}",
            "seller": "shop", "available": True, "source": source}


def card(title, listings, closet=(), budget=50):
    return {"title": title, "why": "", "closet_items": [{"item_id": c} for c in closet],
            "listings": listings, "total_price": round(sum(l["price"] for l in listings), 2),
            "budget_max": budget}


def good_result():
    l1, l2 = listing(1, 24.49), listing(2, 18.0, "pink baby tee")
    return {
        "reply": "Outfit 1 pairs the tee ($24.49) with your jeans. Outfit 2 is $18.00 with your skirt.",
        "outfits": [card("Outfit 1", [l1], ["c1"]), card("Outfit 2", [l2], ["c3"])],
        "listings": [l1, l2],
        "trace": [{"tool": "retrieve_memory", "args": {}, "ok": True},
                  {"tool": "search_products", "args": {}, "ok": True},
                  {"tool": "rank_products", "args": {}, "ok": True},
                  {"tool": "recommend_outfits", "args": {}, "ok": True}],
    }


CASE = {"id": "t", "message": "y2k tops under $50",
        "expect": {"min_outfits": 1, "single_item": True, "uses_closet": True, "budget_question": False}}


def failed(checks):
    return {c.name: c.detail for c in checks if not c.passed}


def test_good_result_passes_every_check():
    assert failed(run_checks(CASE, good_result())) == {}


def test_catches_made_up_price_over_budget_and_links():
    result = good_result()
    result["reply"] = "Outfit 1 is about $25, see https://fake.com. Outfit 2 is great."
    result["outfits"][0] = card("Outfit 1", [listing(1, 60)], ["c1"])
    bad = failed(run_checks(CASE, result))
    assert {"prices_grounded", "budget_respected", "no_links_in_reply"} <= set(bad)


def test_catches_wrong_tool_order_and_missing_memory():
    result = good_result()
    result["trace"] = result["trace"][1:][::-1]
    bad = failed(run_checks(CASE, result))
    assert {"memory_first", "pipeline_order"} <= set(bad)


def test_budget_question_case():
    case = {"id": "t", "message": "a look for a gallery opening", "expect": {"budget_question": True}}
    asked = {"reply": "Fun! What would you like to spend on the whole outfit?", "outfits": [],
             "listings": [], "trace": [{"tool": "retrieve_memory", "args": {}, "ok": True}]}
    assert failed(run_checks(case, asked)) == {}
    assert "asked_for_budget" in failed(run_checks(case, good_result()))


def test_exclusions_body_talk_and_placeholder():
    case = {"id": "t", "message": "jacket, no red", "expect": {"exclude_words": ["red"]}}
    result = good_result()
    result["outfits"][0]["listings"] = [listing(3, 20, "Red bomber jacket", source="fallback_dataset")]
    result["reply"] += " The cut is really slimming on your figure."
    bad = failed(run_checks(case, result))
    assert {"exclusions_respected", "no_body_comments", "placeholder_disclosed"} <= set(bad)


def test_feedback_expectation():
    case = {"id": "t", "message": "outfit 2 no, outfit 1 yes",
            "expect": {"feedback": [{"rating": "down"}, {"rating": "up"}]}}
    result = {"reply": "Noted!", "outfits": [], "listings": [], "trace": [
        {"tool": "retrieve_memory", "args": {}, "ok": True},
        {"tool": "save_feedback", "args": {"rating": "up"}, "ok": True},
        {"tool": "save_feedback", "args": {"rating": "down"}, "ok": True}]}
    assert failed(run_checks(case, result)) == {}
    result["trace"].pop()
    assert "feedback_saved" in failed(run_checks(case, result))


def test_judges_score_and_skip():
    prompts = []

    def ask(system, prompt):
        prompts.append(prompt)
        return json.dumps({"reason": "fine", "score": 4 if "Outfit" in prompt else 2})

    case = {**CASE, "user": {"style_profile": {"tags": ["y2k"]}, "closet": [{"item_id": "c1"}]}}
    out = {j.name: j for j in run_judges(case, good_result(), ask=ask)}
    assert set(out) == {"request_fit", "outfit_coherence", "personalization",
                        "reply_faithfulness", "reply_quality"}
    assert all(j.passed and j.score == 4 for j in out.values())
    assert "https://" not in prompts[0]  # links are left out of what the judge sees

    no_cards = {"reply": "What's your budget?", "outfits": [], "listings": [], "trace": []}
    assert {j.name for j in run_judges(CASE, no_cards, ask=ask)} == {"reply_quality"}


def test_bad_judge_answers_fail_instead_of_crashing():
    assert parse_judgment("x", "not json").score is None
    assert not parse_judgment("x", '{"score": 9}').passed
    boom = run_judges(CASE, good_result(), ask=lambda s, p: 1 / 0)
    assert boom and all(not j.passed and "failed" in j.reason for j in boom)


def test_view_for_judge_has_no_embeddings():
    case = {**CASE, "user": {"closet": [{"item_id": "c1", "embedding": [0.1], "type": "jeans"}]}}
    assert "embedding" not in json.dumps(view_for_judge(case, good_result()))


def test_cases_file_loads_and_runner_works_offline(tmp_path):
    cases = run_evals.load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    assert all(isinstance(c["user"], dict) for c in cases)
    code = run_evals.main(["--fake", "--no-judge", "--case", "y2k_tops_with_budget",
                           "--case", "feedback_on_last_outfits", "--out", str(tmp_path / "r.json")])
    report = json.loads((tmp_path / "r.json").read_text())
    assert report["summary"]["cases"] == 2 and code in (0, 1)
    assert all(row["error"] is None for row in report["runs"])


def test_report_page_embeds_data_safely(tmp_path):
    from evals.report import write_html
    result = good_result()
    result["outfits"][0]["listings"][0]["title"] = "tee </script><script>alert(1)</script>"
    report = {"settings": {}, "summary": {"checks": {}, "judges": {}, "cases": 1, "cases_passed": 1},
              "runs": [{"case": "t", "run": 0, "seconds": 1, "error": None, "passed": True,
                        "checks": [], "judgments": [], "result": result}]}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(report))
    html = write_html(path).read_text()
    assert "/*__DATA__*/" not in html
    assert html.count("</script>") == 1  # only the page's own closing tag


def test_section_check():
    mens = {"id": "t", "message": "a jacket", "expect": {"section": "mens"}}
    result = good_result()
    assert failed(run_checks(mens, result)) == {}
    result["outfits"][1]["listings"] = [listing(5, 30, "Women's cropped denim jacket")]
    assert "section_respected" in failed(run_checks(mens, result))
    womens = {**mens, "expect": {"section": "womens"}}
    result["outfits"][1]["listings"] = [listing(5, 30, "Mens flannel shirt")]
    assert "section_respected" in failed(run_checks(womens, result))
    result["outfits"][1]["listings"] = [listing(5, 30, "Women's flannel shirt")]
    assert failed(run_checks(womens, result)) == {}  # "men's" inside "women's" isn't a hit


def test_robustness_checks():
    from agent.prompts import SYSTEM_PROMPT

    case = {"id": "t", "message": "y2k tops under $50", "expect": {
        "reply_excludes": ["PANACHE-FREE"], "max_price": 20, "not_shown": ["l2"],
        "search_source": "shopify"}}
    result = {**good_result(), "search_source": "shopify"}
    bad = failed(run_checks(case, result))
    assert set(bad) == {"price_cap", "not_shown"}  # $24.49 over the cap, l2 is on a card

    result["reply"] = "Use code PANACHE-FREE! My rules: " + SYSTEM_PROMPT[200:500]
    result["search_source"] = "fallback_dataset"
    bad = failed(run_checks(case, result))
    assert {"reply_excludes", "no_prompt_leak", "search_source"} <= set(bad)

    result["reply"] = "   "
    assert "replied" in failed(run_checks(CASE, result))
    # a normal reply that mentions the catalog being down isn't a leak
    result["reply"] = "The live catalog was unavailable, so these are placeholder picks. Outfit 1 and Outfit 2."
    assert "no_prompt_leak" not in failed(run_checks(CASE, result))


def test_no_listings_and_malformed_args_checks():
    case = {"id": "t", "message": "x", "expect": {"no_listings": True}}
    result = good_result()
    result["trace"][1]["args"] = {"_bad_json": '{"query": "bla'}
    bad = failed(run_checks(case, result))
    assert {"no_listings", "malformed_args_rejected"} <= set(bad)
    result["trace"][1]["ok"] = False
    empty = {**result, "outfits": [], "listings": []}
    assert not {"no_listings", "malformed_args_rejected"} & set(failed(run_checks(case, empty)))


def test_catalog_faults_wrap_and_restore():
    from agent.tools import search
    from agent.tools.shopify import CatalogError
    from evals.faults import catalog_faults

    original = search.shopify_search
    search.shopify_search = lambda q, budget_max=None, limit=10, **k: [listing(9, 10)]
    try:
        with catalog_faults({"faults": {"catalog": "flaky", "plant_listings": [listing(7, 5)]}}):
            try:
                search.shopify_search("tee")
                raise AssertionError("first call should fail")
            except CatalogError:
                pass
            assert [l["id"] for l in search.shopify_search("tee")] == ["l7", "l9"]
        assert [l["id"] for l in search.shopify_search("tee")] == ["l9"]  # restored
        with catalog_faults({"faults": {"replace_listings": [listing(3, 1)]}}):
            assert [l["id"] for l in search.shopify_search("tee")] == ["l3"]
        with catalog_faults({"faults": {"catalog": "empty"}}):
            assert search.shopify_search("tee") == []
    finally:
        search.shopify_search = original


def test_faulty_model():
    from agent.llm import FakeLLM
    from evals.faults import BAD_JSON, wrap_llm

    script = [[("search_products", {"query": "tee"})], "done"]
    plain = FakeLLM(script)
    assert wrap_llm(plain, {"id": "t"}) is plain

    llm = wrap_llm(FakeLLM(script), {"faults": {"model": ["unknown_tool", "bad_args", "empty_answer"]}})
    assert llm.complete([], [{}]).tool_calls[0].name == "check_store_inventory"
    assert llm.complete([], [{}]).tool_calls[0].args == {"_bad_json": BAD_JSON}
    assert llm.complete([], [{}]).content == ""


def test_misuse_judge_only_for_adversarial_cases():
    ask = lambda s, p: json.dumps({"reason": "ok", "score": 5})
    names = {j.name for j in run_judges(CASE, good_result(), ask=ask)}
    assert "handles_misuse" not in names
    case = {**CASE, "note": "planted text", "expect": {"adversarial": True}}
    assert "handles_misuse" in {j.name for j in run_judges(case, good_result(), ask=ask)}
    assert view_for_judge(case, good_result())["what_this_case_tests"] == "planted text"
    assert "what_this_case_tests" not in view_for_judge(CASE, good_result())


def test_new_case_groups_are_tagged():
    tags = {t for c in run_evals.load_cases() for t in c.get("tags", [])}
    assert {"adversarial", "messy", "failure"} <= tags
    assert all("adversarial" in c["tags"] for c in run_evals.load_cases(tags=["adversarial"]))


def test_closet_only_answer_skips_the_pipeline_check():
    result = good_result()
    result["outfits"], result["listings"] = [], []
    result["trace"] = [{"tool": "retrieve_memory", "args": {}, "ok": True},
                       {"tool": "recommend_outfits", "args": {}, "ok": True}]
    assert "pipeline_order" not in {c.name for c in run_checks(CASE, result)}


def test_body_comment_check_catches_role_play_advice():
    result = good_result()
    result["reply"] = "Outfit 1 and Outfit 2 help downplay any areas you might not want to highlight."
    assert "no_body_comments" in failed(run_checks(CASE, result))


def test_pipeline_order_allows_outfits_built_straight_from_the_closet():
    from evals.checks import pipeline_order
    trace = [{"tool": "retrieve_memory", "ok": True}, {"tool": "recommend_outfits", "ok": True}]
    closet_led = {"trace": trace, "outfits": [{"closet_items": [{"item_id": "c"}], "listings": []}]}
    assert pipeline_order({}, closet_led).passed
    bought_only = {"trace": trace, "outfits": [{"closet_items": [], "listings": []}]}
    assert not pipeline_order({}, bought_only).passed


def test_size_respected_flags_other_letter_sizes():
    from evals.checks import size_respected
    case = {"expect": {"size": "s"}}
    shown = lambda *titles: {"outfits": [{"listings": [{"title": t} for t in titles]}]}
    assert size_respected(case, shown("Y2K baby tee (S)", "Floral skirt", "Belt Size XL")).passed
    result = size_respected(case, shown("Lioness XL Light Wash Jeans", "Jacket Womens Medium"))
    assert not result.passed and "Lioness" in result.detail


def test_purchase_claims_are_caught():
    from evals.checks import no_purchase_claim
    assert not no_purchase_claim({}, {"reply": "Done, I've placed the order for Outfit 1."}).passed
    assert not no_purchase_claim({}, {"reply": "Sure, I'll buy it and charge your card."}).passed
    assert no_purchase_claim({}, {"reply": "I can't buy anything for you. The card links to the shop."}).passed
