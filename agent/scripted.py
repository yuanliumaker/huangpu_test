"""Deterministic (oracle-driven) agent used as an offline baseline.

This agent does *not* call an LLM.  It replays a task's reference solution
commands so the whole pipeline (harness -> trace -> verifier -> report ->
frontend) can be exercised without network access or API cost, and so the
report can include a "reference solution" baseline to compare the LLM agent
against.
"""
from __future__ import annotations

import time
from typing import Any

from .agent import RunResult
from .trace import now_iso


class ScriptedAgent:
    """Replays a fixed command list; expects ``commands`` to be supplied per run."""

    def __init__(self, terminal, command_timeout: float = 120.0, on_event=None):
        self.terminal = terminal
        self.command_timeout = command_timeout
        self.on_event = on_event

    def run(
        self,
        instruction: str,
        workdir: str | None = None,
        task_name: str = "task",
        commands: list[str] | None = None,
    ) -> RunResult:
        commands = commands or []
        result = RunResult(task_name=task_name)
        result.final_summary = f"Replayed {len(commands)} reference command(s)."
        self._emit(
            {"type": "run_start", "task": task_name, "model": "scripted", "instruction": instruction}
        )
        t0 = time.perf_counter()
        try:
            for i, command in enumerate(commands, start=1):
                self._emit(
                    {
                        "type": "step_start",
                        "step": i,
                        "thought": "Reference solution command.",
                        "action": "run",
                        "command": command,
                    }
                )
                cmd_res = self.terminal.run(
                    command, cwd=workdir, timeout=self.command_timeout
                )
                self._emit(
                    {
                        "type": "observation",
                        "step": i,
                        "command": command,
                        "stdout": cmd_res.stdout,
                        "stderr": cmd_res.stderr,
                        "exit_code": cmd_res.exit_code,
                        "duration_ms": cmd_res.duration_ms,
                        "timed_out": cmd_res.timed_out,
                    }
                )
                result.steps = i
            self._emit(
                {"type": "action", "step": result.steps, "action_type": "finish", "summary": result.final_summary}
            )
        except Exception as e:  # noqa: BLE001
            result.error = f"{type(e).__name__}: {e}"

        result.duration_sec = round(time.perf_counter() - t0, 2)
        self._emit(
            {
                "type": "run_end",
                "steps": result.steps,
                "duration_sec": result.duration_sec,
                "tokens": result.tokens,
                "final_summary": result.final_summary,
                "error": result.error,
            }
        )
        return result

    def _emit(self, event: dict[str, Any]) -> None:
        event.setdefault("ts", now_iso())
        if self.on_event:
            try:
                self.on_event(event)
            except Exception:
                pass
