"""Run the agent on every case in evals/cases.json and grade the results.

  python -m evals.run_evals                         # real model, live catalog, checks + judges
  python -m evals.run_evals --no-judge              # deterministic checks only
  python -m evals.run_evals --case single_white_tee --repeat 3
  python -m evals.run_evals --offline               # catalog "down": tests the backup data path
  python -m evals.run_evals --fake --no-judge       # scripted model, no API key (harness smoke test)
  python -m evals.run_evals --tag adversarial       # only cases with this tag (also: failure, messy)

Each case runs as its own user in a throwaway data folder, so evals never touch data/users/.
The full report (results, every check and judgment) goes to evals/results/<time>.json,
with a page to look at it in the browser next to it (<time>.html).
Exits with 1 if any deterministic check failed, so it can gate CI.
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

from agent import run_agent, store
from agent.tools import search
from agent.tools.shopify import CatalogError

from .checks import run_checks
from .faults import catalog_faults, wrap_llm
from .judges import run_judges
from .report import write_html

HERE = Path(__file__).resolve().parent
CASES_FILE = HERE / "cases.json"
RESULTS_DIR = HERE / "results"


def load_cases(path=CASES_FILE, only=None, tags=None):
    data = json.loads(Path(path).read_text())
    cases = []
    for case in data["cases"]:
        if only and case["id"] not in only:
            continue
        if tags and not set(tags) & set(case.get("tags", [])):
            continue
        user = data["users"][case["user"]] if isinstance(case.get("user"), str) else case.get("user", {})
        cases.append({**case, "user": user, "user_name": case.get("user")})
    if only and len(cases) != len(set(only)):
        missing = set(only) - {c["id"] for c in cases}
        raise SystemExit(f"unknown case ids: {sorted(missing)}")
    return cases


def seed_user(user_id, case):
    """Write the case's user (profile, closet, feedback, last shown outfits) to the store."""
    user = case.get("user") or {}
    record = store.load_user(user_id)
    record["style_profile"] = user.get("style_profile")
    record["closet"] = [dict(i) for i in user.get("closet", [])]
    record["feedback"] = list(user.get("feedback", []))
    if case.get("last_shown"):
        firsts = [m["content"] for m in case.get("history", []) if m["role"] == "user"]
        record["last_shown"] = {"at": int(time.time()) - 60,
                                "conversation": firsts[0] if firsts else case["message"],
                                **case["last_shown"]}
    store.save_user(user_id, record)


def make_llm(case, fake):
    if fake:
        from run_demo import scripted_model
        return scripted_model(case["message"])
    from agent.llm import OpenAILLM
    return OpenAILLM()


def run_case(case, fake=False, run_no=0):
    user_id = f"eval-{case['id']}-{run_no}"
    seed_user(user_id, case)
    started = time.time()
    try:
        with catalog_faults(case):
            result = run_agent(case["message"], user_id, wrap_llm(make_llm(case, fake), case),
                               history=case.get("history"), preferences=case.get("preferences"))
        error = None
    except Exception as e:  # report it as a failed case and keep going
        result, error = {"reply": "", "outfits": [], "listings": [], "trace": []}, repr(e)
    return result, error, round(time.time() - started, 1)


def go_offline():
    def down(*args, **kwargs):
        raise CatalogError("catalog switched off for this eval run")
    search.shopify_search = down


def summarize(rows):
    by_check, by_judge = {}, {}
    for row in rows:
        for c in row["checks"]:
            by_check.setdefault(c["name"], []).append(c["passed"])
        for j in row["judgments"]:
            by_judge.setdefault(j["name"], []).append(j)
    checks = {name: {"passed": sum(v), "total": len(v)} for name, v in by_check.items()}
    judges = {}
    for name, js in by_judge.items():
        scores = [j["score"] for j in js if j["score"] is not None]
        judges[name] = {"passed": sum(j["passed"] for j in js), "total": len(js),
                        "mean_score": round(sum(scores) / len(scores), 2) if scores else None}
    by_tag = {}
    for row in rows:
        for tag in row.get("tags") or ["core"]:
            by_tag.setdefault(tag, []).append(row["passed"])
    tags = {name: {"passed": sum(v), "total": len(v)} for name, v in by_tag.items()}
    return {"checks": checks, "judges": judges, "tags": tags,
            "cases_passed": sum(r["passed"] for r in rows), "cases": len(rows)}


def print_report(rows, summary):
    for row in rows:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"\n[{mark}] {row['case']} (run {row['run']}, {row['seconds']}s)")
        if row["error"]:
            print(f"   crashed: {row['error']}")
        for c in row["checks"]:
            if not c["passed"]:
                print(f"   x {c['name']}: {c['detail']}")
        for j in row["judgments"]:
            flag = " " if j["passed"] else "x"
            print(f"   {flag} judge {j['name']}: {j['score']}/5  {j['reason'][:160]}")

    print("\n=== deterministic checks ===")
    for name, s in sorted(summary["checks"].items()):
        print(f"  {name:24} {s['passed']}/{s['total']}")
    if summary["judges"]:
        print("\n=== LLM judges (pass = 4+) ===")
        for name, s in sorted(summary["judges"].items()):
            print(f"  {name:24} {s['passed']}/{s['total']}   mean {s['mean_score']}")
    print("\n=== cases passing, by tag ===")
    for name, s in sorted(summary.get("tags", {}).items()):
        print(f"  {name:24} {s['passed']}/{s['total']}")
    print(f"\ncases with every check passing: {summary['cases_passed']}/{summary['cases']}")


def main(argv=None):
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", action="append", help="only this case id (repeatable)")
    p.add_argument("--tag", action="append", help="only cases with this tag (repeatable)")
    p.add_argument("--repeat", type=int, default=1, help="runs per case; models vary run to run")
    p.add_argument("--fake", action="store_true", help="scripted model instead of OpenAI")
    p.add_argument("--offline", action="store_true", help="catalog unavailable, use backup data")
    p.add_argument("--no-judge", action="store_true", help="skip the LLM judges")
    p.add_argument("--cases", default=str(CASES_FILE), help="cases file")
    p.add_argument("--out", help="report path (default evals/results/<time>.json)")
    a = p.parse_args(argv)

    judging = not a.no_judge
    if judging and not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set, skipping the LLM judges")
        judging = False
    if a.offline:
        go_offline()

    cases = load_cases(a.cases, a.case, a.tag)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["PANACHE_DATA_DIR"] = tmp  # never read or write real users
        for case in cases:
            for run_no in range(a.repeat):
                print(f"running {case['id']} ({run_no + 1}/{a.repeat}) ...", flush=True)
                result, error, seconds = run_case(case, a.fake, run_no)
                checks = [c.to_dict() for c in run_checks(case, result)]
                judgments = [j.to_dict() for j in run_judges(case, result)] if judging and not error else []
                rows.append({"case": case["id"], "run": run_no, "seconds": seconds, "error": error,
                             "tags": case.get("tags", []),
                             "input": {k: case.get(k) for k in ("message", "history", "preferences", "faults")}
                                      | {"user": case.get("user_name")},
                             "passed": not error and all(c["passed"] for c in checks),
                             "checks": checks, "judgments": judgments,
                             "result": {k: result.get(k) for k in
                                        ("reply", "outfits", "search_source", "trace", "hit_tool_limit")}})

    summary = summarize(rows)
    print_report(rows, summary)

    out = Path(a.out) if a.out else RESULTS_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"settings": {"fake": a.fake, "offline": a.offline, "repeat": a.repeat,
                                            "model": os.getenv("OPENAI_MODEL"),
                                            "judge_model": os.getenv("OPENAI_JUDGE_MODEL")},
                               "generated": time.strftime("%Y-%m-%d %H:%M"),
                               "summary": summary, "runs": rows}, indent=1, default=str))
    print(f"report: {out}")
    print(f"report page: {write_html(out)}  (open it in a browser)")
    return 0 if summary["cases_passed"] == summary["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
