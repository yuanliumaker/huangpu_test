"""Run a task end-to-end: setup -> agent -> verify -> result + trace."""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from agent import LLMClient, ReActAgent, RunResult, ScriptedAgent
from agent.trace import JsonlTrace
from backend import make_terminal

from .tasks import LocalTask

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = PROJECT_ROOT / "runs"


def new_run_id(task_name: str) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    return f"{stamp}-{task_name}-{uuid.uuid4().hex[:6]}"


def run_task(
    task: LocalTask,
    mode: str = "llm",
    model: str | None = None,
    max_steps: int = 100,
    backend: str = "local",
    command_timeout: float = 300.0,
    runs_dir: Path | None = None,
    run_id: str | None = None,
) -> dict:
    runs_dir = runs_dir or RUNS_DIR
    run_id = run_id or new_run_id(task.name)
    run_dir = runs_dir / run_id
    sandbox = run_dir / "sandbox"
    sandbox.mkdir(parents=True, exist_ok=True)

    # Reproduce the task's initial state.
    task.setup(sandbox)

    terminal = make_terminal(backend, cwd=str(sandbox))
    trace = JsonlTrace(str(run_dir / "trace.jsonl"))

    result = RunResult(task_name=task.name)
    verifier_message = ""
    try:
        if mode == "scripted":
            agent = ScriptedAgent(terminal, command_timeout=command_timeout, on_event=trace.emit)
            result = agent.run(
                task.instruction,
                workdir=str(sandbox),
                task_name=task.name,
                commands=task.oracle_commands,
            )
        else:
            llm = LLMClient(model=model)
            agent = ReActAgent(
                llm, terminal, max_steps=max_steps, command_timeout=command_timeout, on_event=trace.emit
            )
            result = agent.run(task.instruction, workdir=str(sandbox), task_name=task.name)

        passed, verifier_message = task.verify(sandbox)
        result.reward = 1 if passed else 0
        result.passed = passed
        if result.error and not passed:
            result.status = "error"
        else:
            result.status = "passed" if passed else "failed"
        trace.emit(
            {
                "type": "verification",
                "reward": result.reward,
                "passed": passed,
                "message": verifier_message,
            }
        )
    except Exception as e:  # noqa: BLE001
        # 保留 agent 已记录的 steps/tokens/final_summary，仅标记 error。
        result.status = "error"
        result.error = f"{type(e).__name__}: {e}"
        verifier_message = f"harness error: {e}"
        trace.emit(
            {"type": "verification", "reward": 0, "passed": False, "message": verifier_message}
        )
    finally:
        terminal.close()
        trace.close()

    summary = {
        "run_id": run_id,
        "task": task.name,
        "title": task.title,
        "source": task.source,
        "category": task.category,
        "difficulty": task.difficulty,
        "mode": mode,
        "model": model or (getattr(agent, "llm", None) and getattr(agent.llm, "model", "")) or "scripted",
        "backend": backend,
        "status": result.status,
        "reward": result.reward,
        "passed": result.passed,
        "steps": result.steps,
        "duration_sec": result.duration_sec,
        "tokens": result.tokens,
        "final_summary": result.final_summary,
        "verifier_message": verifier_message,
        "error": result.error,
        "instruction": task.instruction,
    }
    (run_dir / "result.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary
