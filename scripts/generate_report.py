"""Generate the comprehensive report from existing run results.

Usage:
    python scripts/generate_report.py            # writes report/output/report.html + report.md
    python scripts/generate_report.py --format md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harness import RUNS_DIR, collect_results, summarize  # noqa: E402
from report.generate import generate_html_report, generate_markdown_report  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "report" / "output"


def main() -> int:
    p = argparse.ArgumentParser(description="Generate the evaluation report")
    p.add_argument("--format", choices=["html", "md", "both"], default="both")
    p.add_argument("--runs-dir", default=None)
    args = p.parse_args()

    runs_dir = Path(args.runs_dir) if args.runs_dir else RUNS_DIR
    results = collect_results(runs_dir)
    summary = summarize(results)
    OUT.mkdir(parents=True, exist_ok=True)

    if args.format in ("html", "both"):
        html = generate_html_report(summary, results, runs_dir)
        (OUT / "report.html").write_text(html, encoding="utf-8")
        print(f"HTML report -> {OUT / 'report.html'}")

    if args.format in ("md", "both"):
        md = generate_markdown_report(summary, results, runs_dir)
        (OUT / "report.md").write_text(md, encoding="utf-8")
        print(f"Markdown report -> {OUT / 'report.md'}")

    print(f"accuracy = {summary['accuracy']:.0%} ({summary['n_passed']}/{summary['total_trials']} trials, {summary['n_tasks']} tasks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
