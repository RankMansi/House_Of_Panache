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
