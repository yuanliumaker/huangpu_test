"""CLI: run the agent against terminal-bench tasks (local or Docker).

Examples
--------
    # Local adaptations (default), LLM agent:
    python scripts/run_eval.py

    # Offline baseline on local adaptations:
    python scripts/run_eval.py --mode scripted

    # Real Docker-container tasks (requires Docker daemon):
    python scripts/run_eval.py --backend docker --tasks fix-git sqlite-db-truncate

    # Build the image from the task's Dockerfile instead of pulling:
    python scripts/run_eval.py --backend docker --tasks fix-git --build

    # List tasks for a backend:
    python scripts/run_eval.py --list-tasks --backend docker
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harness import RUNS_DIR, collect_results, load_tasks, run_task, summarize  # noqa: E402
from harness.docker_runner import run_docker_task  # noqa: E402
from harness.docker_tasks import default_tasks_dir, gpu_tasks, list_docker_tasks, load_docker_task  # noqa: E402

SUMMARY_KEYS = ("n_tasks", "total_trials", "n_passed", "n_failed", "n_error", "accuracy")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run the terminal-bench agent")
    p.add_argument("--tasks", nargs="*", help="task names (default: all)")
    p.add_argument("--mode", choices=["llm", "scripted"], default="llm")
    p.add_argument("--model", default=None, help="model id (default: env/default)")
    p.add_argument("--max-steps", type=int, default=100)
    p.add_argument("--backend", default="local", choices=["local", "docker", "harbor"])
    p.add_argument("--build", action="store_true", help="(docker) build image instead of pull")
    p.add_argument("--keep-images", action="store_true", help="(docker) keep pulled images after each run")
    p.add_argument("--skip-gpu", action="store_true", help="(docker) skip GPU / deep-learning tasks")
    p.add_argument("--resume", action="store_true", help="(docker) skip tasks that already have a result.json in runs-dir")
    p.add_argument("--workers", type=int, default=1, help="(docker) 并行运行的任务数（1=串行）")
    p.add_argument("--command-timeout", type=float, default=300.0)
    p.add_argument("--runs-dir", default=None)
    p.add_argument("--list-tasks", action="store_true", help="list available tasks and exit")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    runs_dir = Path(args.runs_dir) if args.runs_dir else None

    if args.list_tasks:
        if args.backend == "docker":
            names = list_docker_tasks(default_tasks_dir())
            print(f"{len(names)} docker tasks:")
            print("\n".join(names))
        else:
            for t in load_tasks():
                print(f"{t.name:<18} {t.title}  [{t.difficulty}/{t.category}]")
        return 0

    if args.backend == "docker":
        return _run_docker(args, runs_dir)

    tasks = load_tasks()
    by_name = {t.name: t for t in tasks}
    selected = [by_name[n] for n in args.tasks] if args.tasks else tasks
    if args.tasks:
        missing = [n for n in args.tasks if n not in by_name]
        if missing:
            print(f"unknown tasks: {missing}; available: {list(by_name)}")
            return 2

    for task in selected:
        print(f"\n=== [{task.name}] {task.title} (mode={args.mode}) ===")
        res = run_task(
            task,
            mode=args.mode,
            model=args.model,
            max_steps=args.max_steps,
            backend="local",
            command_timeout=args.command_timeout,
            runs_dir=runs_dir,
        )
        _report_run(res)

    _report_summary(collect_results(runs_dir))
    return 0


def _task_done(runs_dir: Path, name: str) -> bool:
    """Return True if any result.json under runs_dir already recorded this task."""
    if not runs_dir or not runs_dir.is_dir():
        return False
    for d in runs_dir.iterdir():
        rj = d / "result.json"
        if not rj.exists():
            continue
        try:
            if json.loads(rj.read_text(encoding="utf-8")).get("task") == name:
                return True
        except (OSError, ValueError):
            continue
    return False


def _run_docker(args, runs_dir) -> int:
    runs_dir = runs_dir or RUNS_DIR
    tasks_dir = default_tasks_dir()
    all_names = list_docker_tasks(tasks_dir)
    if args.skip_gpu:
        skip = gpu_tasks()
        skipped = sorted(n for n in all_names if n in skip)
        all_names = [n for n in all_names if n not in skip]
        print(f"跳过 {len(skipped)} 个 GPU/深度学习任务：{', '.join(skipped)}")
        print(f"剩余 {len(all_names)} 个非 GPU 任务")
    by_name = {n: n for n in all_names}
    selected = [n for n in args.tasks] if args.tasks else all_names
    missing = [n for n in selected if n not in by_name]
    if missing:
        print(f"unknown tasks: {missing}")
        print(f"available ({len(all_names)}): " + ", ".join(all_names[:20]) + " ...")
        return 2

    workers = max(1, int(getattr(args, "workers", 1) or 1))
    _print = threading.Lock()

    def run_one(i: int, name: str):
        if args.resume and _task_done(runs_dir, name):
            return name, None, None
        try:
            task = load_docker_task(tasks_dir / name)
            res = run_docker_task(
                task,
                mode=args.mode,
                model=args.model,
                max_steps=args.max_steps,
                command_timeout=args.command_timeout,
                build=args.build,
                cleanup_image=not args.keep_images,
                runs_dir=runs_dir,
            )
            return name, res, None
        except Exception as e:  # noqa: BLE001 - keep going on any per-task failure
            return name, None, f"{type(e).__name__}: {e}"

    def report(i: int, name: str, res, err) -> None:
        with _print:
            print(f"\n=== [{i}/{len(selected)}] [{name}] (docker, mode={args.mode}) ===")
            if res is None and err is None:
                print("    (resume) 已完成任务，跳过")
            elif err:
                print(f"    ERROR loading/running task {name}: {err}")
            else:
                _report_run(res)

    if workers <= 1:
        for i, name in enumerate(selected, 1):
            n2, res, err = run_one(i, name)
            report(i, n2, res, err)
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(run_one, i, name): (i, name) for i, name in enumerate(selected, 1)}
            for fut in as_completed(futures):
                i, name = futures[fut]
                n2, res, err = fut.result()
                report(i, n2, res, err)

    _report_summary(collect_results(runs_dir))
    return 0


def _report_run(res: dict) -> None:
    icon = "PASS" if res["passed"] else ("ERROR" if res["status"] == "error" else "FAIL")
    print(
        f"    {icon}  reward={res['reward']}  steps={res['steps']}  "
        f"dur={res['duration_sec']}s  tokens={res['tokens']['total']}"
    )
    if res["verifier_message"]:
        print(f"    verifier: {res['verifier_message']}")
    if res["error"]:
        print(f"    error: {res['error']}")


def _report_summary(results) -> None:
    s = summarize(results)
    print("\n=== SUMMARY ===")
    print(json.dumps({k: s[k] for k in SUMMARY_KEYS}, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
