"""Evaluation harness: reproduces terminal-bench's instruction -> trajectory ->
verifier -> 0/1 reward semantics on locally-runnable task adaptations."""
from .results import collect_results, summarize
from .runner import RUNS_DIR, run_task
from .tasks import LocalTask, load_tasks

__all__ = [
    "LocalTask",
    "load_tasks",
    "run_task",
    "RUNS_DIR",
    "collect_results",
    "summarize",
]
