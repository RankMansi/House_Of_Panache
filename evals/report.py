"""Turn an eval report (JSON) into one HTML page you can open in a browser.

  python -m evals.report                              # newest report in evals/results/
  python -m evals.report evals/results/latest.json    # a specific one
  python -m evals.report --open                       # and open it

run_evals.py writes the HTML next to every JSON report, so this is only needed for old
reports or after changing the template.
"""
import argparse
import json
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "report_template.html"
RESULTS_DIR = HERE / "results"
CASES_FILE = HERE / "cases.json"


def _inputs(report, cases_file=CASES_FILE):
    """What each case asked: from the report if it has it, else from cases.json."""
    inputs = {}
    try:
        for case in json.loads(Path(cases_file).read_text())["cases"]:
            inputs[case["id"]] = {k: case.get(k) for k in ("message", "history", "preferences", "user")}
    except (OSError, ValueError, KeyError):
        pass
    for row in report.get("runs", []):
        if row.get("input"):
            inputs[row["case"]] = row["input"]
    return inputs


def render(report, generated=None):
    data = {**report, "inputs": _inputs(report),
            "generated": generated or report.get("generated") or time.strftime("%Y-%m-%d %H:%M")}
    # listing titles come from stores: keep them from closing the script tag
    blob = json.dumps(data, default=str).replace("</", "<\\/").replace("<!--", "<\\!--")
    return TEMPLATE.read_text().replace("/*__DATA__*/null", blob)


def write_html(json_path, html_path=None):
    json_path = Path(json_path)
    report = json.loads(json_path.read_text())
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(json_path.stat().st_mtime))
    html_path = Path(html_path) if html_path else json_path.with_suffix(".html")
    html_path.write_text(render(report, report.get("generated") or stamp))
    return html_path


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("report", nargs="?", help="report JSON (default: newest in evals/results/)")
    p.add_argument("--out", help="HTML path (default: next to the JSON)")
    p.add_argument("--open", action="store_true", help="open it in the browser")
    a = p.parse_args(argv)
    path = a.report or max(RESULTS_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, default=None)
    if not path:
        raise SystemExit("no reports in evals/results/ yet: run python -m evals.run_evals first")
    out = write_html(path, a.out)
    print(f"report page: {out}")
    if a.open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
