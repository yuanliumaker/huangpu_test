"""Evaluation server.

Provides a JSON API for the React frontend:

    GET  /api/health                 -> liveness
    GET  /api/tasks                  -> task catalog (local + full benchmark info)
    GET  /api/runs                   -> all run summaries
    POST /api/run                    -> start a run (background thread)
    GET  /api/run/{run_id}           -> single run summary (+ running state)
    GET  /api/run/{run_id}/trace     -> trace events (live, partial while running)
    GET  /api/summary                -> aggregate summary
    GET  /api/report                 -> generated HTML report
    GET  /api/status                 -> short aggregate status for the dashboard

Runs execute in a background thread pool; the frontend polls the trace endpoint
to render a run's steps as they happen.
"""
from __future__ import annotations

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.trace import load_trace
from harness import collect_results, load_tasks, run_task, summarize
from harness.docker_tasks import default_tasks_dir, list_docker_task_meta
from report.generate import generate_html_report

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
REPORT_DIR = PROJECT_ROOT / "report" / "output"
# Runs directory is configurable so the dashboard can watch the long-running
# full-benchmark runs (e.g. TB_RUNS_DIR=runs_full89) instead of the default.
RUNS_DIR = Path(os.environ.get("TB_RUNS_DIR", str(PROJECT_ROOT / "runs")))

app = FastAPI(title="Terminal-Bench Agent Evaluator", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_executor = ThreadPoolExecutor(max_workers=2)
_running: dict[str, dict] = {}
_lock = threading.Lock()

# Cache of the task catalog (loaded once; tasks are static).
_TASKS = load_tasks()
# Metadata for all 89 published real tasks (name/category/difficulty/gpu flag),
# served to the dashboard so it can show the full benchmark, not just 3 local ones.
_DOCKER_TASKS = list_docker_task_meta(default_tasks_dir())


def _running_runs() -> list[dict]:
    """List runs currently in progress (trace.jsonl exists, result.json not yet)."""
    out: list[dict] = []
    if not RUNS_DIR.is_dir():
        return out
    for d in sorted(RUNS_DIR.iterdir()):
        if not d.is_dir() or (d / "result.json").exists():
            continue
        trace = d / "trace.jsonl"
        if not trace.exists():
            continue
        task, steps, model = "", 0, ""
        try:
            for line in trace.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                t = e.get("type")
                if t == "run_start":
                    task = e.get("task", "")
                    model = e.get("model", "")
                elif t == "step_start":
                    steps = e.get("step", steps)
        except OSError:
            pass
        out.append({"run_id": d.name, "task": task, "steps": steps, "model": model})
    return out


class RunRequest(BaseModel):
    task: str
    mode: str = "llm"  # "llm" | "scripted"
    model: str | None = None
    max_steps: int = 30
    backend: str = "local"


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "running": len(_running)}


@app.get("/api/tasks")
def tasks() -> dict:
    local = [
        {
            "name": t.name,
            "title": t.title,
            "category": t.category,
            "difficulty": t.difficulty,
            "source": t.source,
            "instruction": t.instruction,
        }
        for t in _TASKS
    ]
    return {"local": local, "docker": _DOCKER_TASKS, "full_benchmark": _full_benchmark_info()}


def _full_benchmark_info() -> dict:
    """Report the published benchmark scale (reference only)."""
    tasks_dir = PROJECT_ROOT / "terminal-bench-2-1-main" / "tasks"
    count = 0
    if tasks_dir.is_dir():
        count = sum(1 for d in tasks_dir.iterdir() if (d / "task.toml").exists())
    return {
        "published_task_count": count,
        "note": "Published tasks run in Docker; this environment runs the locally-adapted subset.",
    }


@app.get("/api/runs")
def list_runs() -> dict:
    return {"runs": collect_results(RUNS_DIR), "running": _running_runs()}


@app.get("/api/status")
def status() -> dict:
    s = summarize(collect_results(RUNS_DIR))
    return {k: s[k] for k in ("n_tasks", "total_trials", "n_passed", "n_failed", "n_error", "accuracy")}


@app.get("/api/summary")
def summary() -> dict:
    return summarize(collect_results(RUNS_DIR))


@app.post("/api/run")
def start_run(req: RunRequest) -> JSONResponse:
    by_name = {t.name: t for t in _TASKS}
    if req.task not in by_name:
        raise HTTPException(status_code=404, detail=f"unknown task {req.task!r}")
    task = by_name[req.task]

    # Reserve a run id up front so the frontend can poll immediately.
    from harness.runner import new_run_id

    run_id = new_run_id(req.task)
    with _lock:
        _running[run_id] = {"status": "running", "task": req.task, "mode": req.mode}

    def _worker() -> None:
        try:
            run_task(
                task,
                mode=req.mode,
                model=req.model,
                max_steps=req.max_steps,
                backend=req.backend,
                runs_dir=RUNS_DIR,
                run_id=run_id,
            )
        except Exception as e:  # noqa: BLE001
            with _lock:
                _running[run_id] = {"status": "error", "task": req.task, "error": str(e)}
        finally:
            with _lock:
                _running[run_id] = {"status": "done", "task": req.task}

    _executor.submit(_worker)
    return JSONResponse({"run_id": run_id, "status": "running"})


@app.get("/api/run/{run_id}")
def get_run(run_id: str) -> dict:
    rj = RUNS_DIR / run_id / "result.json"
    with _lock:
        running = _running.get(run_id)
    if rj.exists():
        data = json.loads(rj.read_text(encoding="utf-8"))
        data["live"] = False
        return data
    if running:
        return {"run_id": run_id, "status": "running", "live": True, **running}
    raise HTTPException(status_code=404, detail="run not found")


@app.get("/api/run/{run_id}/trace")
def get_trace(run_id: str) -> dict:
    path = RUNS_DIR / run_id / "trace.jsonl"
    if not path.exists():
        # tolerate a tiny startup gap before the run dir is created
        return {"events": [], "complete": False}
    events = load_trace(str(path))
    complete = (RUNS_DIR / run_id / "result.json").exists()
    return {"events": events, "complete": complete}


@app.get("/api/report", response_class=HTMLResponse)
def report() -> HTMLResponse:
    results = collect_results(RUNS_DIR)
    summary = summarize(results)
    html = generate_html_report(summary, results, RUNS_DIR)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "report.html").write_text(html, encoding="utf-8")
    return HTMLResponse(html)


# Serve the built frontend (if present) at the root.
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
