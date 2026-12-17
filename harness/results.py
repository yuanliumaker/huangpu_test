"""Aggregate per-run results into a summary suitable for the report + frontend."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .runner import RUNS_DIR


def collect_results(runs_dir: Path | None = None) -> list[dict]:
    runs_dir = runs_dir or RUNS_DIR
    results: list[dict] = []
    if not runs_dir.is_dir():
        return results
    for rj in sorted(runs_dir.glob("*/result.json")):
        try:
            results.append(json.loads(rj.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return results


def _classify(run: dict) -> str:
    if run["status"] == "passed":
        return "passed"
    err = (run.get("error") or "").lower()
    if "timeout" in err or "timed out" in err:
        return "timeout"
    if run["status"] == "error":
        return "agent_error"
    return "verifier_fail"


def summarize(results: list[dict]) -> dict:
    total = len(results)
    n_passed = sum(1 for r in results if r["passed"])
    n_error = sum(1 for r in results if r["status"] == "error")
    n_failed = sum(1 for r in results if r["status"] == "failed")

    by_category: dict[str, dict] = {}
    by_task: dict[str, dict] = {}
    classification: dict[str, int] = {}
    for r in results:
        cat = r.get("category", "unknown")
        t = by_category.setdefault(cat, {"total": 0, "passed": 0, "tasks": {}})
        t["total"] += 1
        t["passed"] += 1 if r["passed"] else 0
        t["tasks"].setdefault(r["task"], {"total": 0, "passed": 0})
        t["tasks"][r["task"]]["total"] += 1
        t["tasks"][r["task"]]["passed"] += 1 if r["passed"] else 0

        tt = by_task.setdefault(r["task"], {"total": 0, "passed": 0})
        tt["total"] += 1
        tt["passed"] += 1 if r["passed"] else 0

        classification[_classify(r)] = classification.get(_classify(r), 0) + 1

    tokens = {"input": 0, "output": 0, "total": 0}
    duration = 0.0
    for r in results:
        tk = r.get("tokens") or {}
        tokens["input"] += tk.get("input", 0)
        tokens["output"] += tk.get("output", 0)
        tokens["total"] += tk.get("total", 0)
        duration += r.get("duration_sec", 0.0)

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "n_tasks": len({r["task"] for r in results}),
        "total_trials": total,
        "n_passed": n_passed,
        "n_failed": n_failed,
        "n_error": n_error,
        "accuracy": round(n_passed / total, 4) if total else 0.0,
        "by_category": by_category,
        "by_task": by_task,
        "classification": classification,
        "totals": {
            "tokens": tokens,
            "duration_sec": round(duration, 2),
            "cost_usd": 0.0,
        },
        "runs": results,
    }
