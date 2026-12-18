"""The ReAct terminal agent.

The agent receives a task instruction and a terminal, then loops:
    think -> issue a shell command -> observe -> repeat
until it signals ``finish``, exhausts its step budget, or times out.

It emits structured events on every transition so the trace can be streamed to
a live frontend and later analysed by the report generator.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .llm import LLMClient
from .protocol import SYSTEM_PROMPT, initial_user_message, observation_message, parse_response
from .trace import now_iso

MAX_OBSERVATION_CHARS = 20000
# A command retried this many times in a row (near-identical, ignoring whitespace)
# triggers an anti-loop warning injected into the next observation.  The hard tasks
# that exhaust max_steps mostly don't run out of *ideas* — they run the same command
# (or trivially-edited variants) over and over, re-parsing the same file or re-fetching
# the same URL instead of diagnosing the root cause.
REPEAT_WARN_AT = 3
# Bound the conversation history: reasoning models (deepseek-v4-pro) spend output
# tokens on internal thinking before the visible text block, and a long prompt
# makes them think so long that they exhaust the max_tokens budget and return an
# empty text block (the "5 consecutive empty responses" failure).  Keeping only
# the most recent turns bounds the prompt size; terminal state persists, so the
# agent can re-inspect anything it needs.
MAX_HISTORY_PAIRS = 20


def _trim_history(history: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep the task message + the last MAX_HISTORY_PAIRS (assistant, user) pairs.

    ``history`` always has the shape ``[task(user), assistant, user(obs), assistant,
    user(obs), ...]`` — i.e. an odd length ending in a user observation.  Taking an
    even number of trailing messages therefore starts on an assistant, so role
    alternation is preserved after the leading task message.
    """
    max_msgs = 1 + 2 * MAX_HISTORY_PAIRS
    if len(history) <= max_msgs:
        return history
    return [history[0]] + history[-(2 * MAX_HISTORY_PAIRS):]


def _command_key(command: str) -> str:
    """Normalise a command for duplicate detection.

    Collapse whitespace and keep a bounded prefix so that a retry with a small
    edit (e.g. a different argument deep in a long pipeline) still compares equal
    to its predecessors, but genuinely different commands don't.
    """
    return " ".join(command.split())[:80]


def _stuck_note(run_len: int) -> str:
    return (
        f"\n\n[ANTI-LOOP] You have now run essentially the same command {run_len} "
        "times in a row without making progress. STOP retrying. Diagnose the ROOT "
        "CAUSE of why it is not working — the most common causes are: (1) a wrong "
        "assumption about a file's format (e.g. comma vs tab delimiter, decimal "
        "comma), (2) a missing/failed dependency or network fetch, (3) a wrong file "
        "path, or (4) a fundamentally wrong approach. Then switch to a DIFFERENT "
        "strategy. If the command already succeeded (exit 0) but you keep re-running "
        "it, move on to the next step of the task instead."
    )


def _stuck_file_note(paths: list[str]) -> str:
    joined = ", ".join(sorted(set(paths))[:5])
    return (
        f"\n\n[ANTI-LOOP] You have repeatedly read/parsed the same file(s) — {joined} — "
        "with only cosmetic variations in the command, and are not converging. STOP and "
        "inspect the raw bytes with `xxd`, `od -c`, or `cat -A` to settle the exact "
        "format (delimiters, decimal separators, line endings, encoding) ONCE, then "
        "write a single correct parser. If you have already loaded the data successfully, "
        "move on to the actual task instead of re-parsing."
    )


_PATH_RE = re.compile(
    r"(?:^|[\s'\"<>])(/?[\w./~-]+\.(?:dat|txt|csv|tsv|json|py|sh|c|h|rs|cpp|cc|s|bin|xml|yaml|yml|md|log|png|jpe?g|mp4|avi|zip|gz|tar|out|npz|pkl))\b"
)


def _paths(command: str) -> set[str]:
    """File paths a command references (best-effort), for repetition detection."""
    return {m.group(1) for m in _PATH_RE.finditer(command)}


@dataclass
class RunResult:
    task_name: str
    status: str = "error"  # "passed" | "failed" | "error"
    reward: int = 0
    passed: bool = False
    steps: int = 0
    duration_sec: float = 0.0
    final_summary: str = ""
    error: str | None = None
    tokens: dict[str, int] = field(
        default_factory=lambda: {"input": 0, "output": 0, "total": 0}
    )
    events: list[dict[str, Any]] = field(default_factory=list)


class ReActAgent:
    def __init__(
        self,
        llm: LLMClient,
        terminal,
        max_steps: int = 100,
        command_timeout: float = 300.0,
        max_consecutive_errors: int = 5,
        on_event=None,
    ):
        self.llm = llm
        self.terminal = terminal
        self.max_steps = max_steps
        self.command_timeout = command_timeout
        self.max_consecutive_errors = max_consecutive_errors
        self.on_event = on_event
        # Recent (normalised) commands, for the anti-loop repetition detector.
        self._recent_cmds: list[str] = []
        # Recent sets of file paths referenced, to catch "re-parse the same file
        # with cosmetic command variations" loops (e.g. raman-fitting).
        self._recent_paths: list[set[str]] = []
        # Step at which the file-loop warning last fired (cooldown keeps the
        # warning salient instead of noisy on every step).
        self._last_file_warn_step = -10

    def _emit(self, event: dict[str, Any]) -> None:
        event.setdefault("ts", now_iso())
        self.events.append(event)
        if self.on_event:
            try:
                self.on_event(event)
            except Exception:
                pass

    def run(self, instruction: str, workdir: str | None = None, task_name: str = "task") -> RunResult:
        self.events: list[dict[str, Any]] = []
        t0 = time.perf_counter()
        result = RunResult(task_name=task_name)
        self._emit(
            {
                "type": "run_start",
                "task": task_name,
                "model": self.llm.model,
                "instruction": instruction,
            }
        )

        history: list[dict[str, str]] = [
            {"role": "user", "content": initial_user_message(instruction)}
        ]
        tokens = {"input": 0, "output": 0}

        try:
            step = 0
            consecutive_errors = 0
            for step in range(1, self.max_steps + 1):
                self._emit({"type": "step_start", "step": step})

                history = _trim_history(history)
                resp = self.llm.complete(SYSTEM_PROMPT, history)
                tokens["input"] += resp.input_tokens
                tokens["output"] += resp.output_tokens

                obj = parse_response(resp.text)
                thought = obj.get("thought", "") or ""
                action = obj.get("action", "")

                if action == "error":
                    consecutive_errors += 1
                    self._emit(
                        {
                            "type": "thought",
                            "step": step,
                            "text": f"(unparseable response) {obj.get('thought', '')[:500]}",
                        }
                    )
                    if consecutive_errors >= self.max_consecutive_errors:
                        result.error = (
                            f"agent gave {consecutive_errors} consecutive "
                            "unparseable/empty responses"
                        )
                        break
                    history.append({"role": "assistant", "content": resp.text})
                    history.append({"role": "user", "content": "Invalid response. " + nudge()})
                    continue

                if action == "finish":
                    summary = obj.get("summary", thought) or thought
                    self._emit({"type": "thought", "step": step, "text": thought})
                    self._emit(
                        {
                            "type": "action",
                            "step": step,
                            "action_type": "finish",
                            "summary": summary,
                        }
                    )
                    result.final_summary = summary
                    break

                command = (obj.get("command") or "").strip()
                if not command:
                    consecutive_errors += 1
                    self._emit({"type": "thought", "step": step, "text": thought})
                    if consecutive_errors >= self.max_consecutive_errors:
                        result.error = (
                            f"agent gave {consecutive_errors} consecutive responses "
                            "without a command"
                        )
                        break
                    history.append({"role": "assistant", "content": resp.text})
                    history.append({"role": "user", "content": nudge()})
                    continue

                consecutive_errors = 0
                self._emit({"type": "thought", "step": step, "text": thought})
                self._emit(
                    {
                        "type": "action",
                        "step": step,
                        "action_type": "run",
                        "command": command,
                    }
                )

                cmd_res = self.terminal.run(
                    command, cwd=workdir, timeout=self.command_timeout
                )
                combined = cmd_res.combined(limit=MAX_OBSERVATION_CHARS)

                # Anti-loop: if the agent keeps re-issuing the same command (or
                # near-identical variants), warn it and push it to diagnose the
                # root cause rather than spin its wheels until max_steps.
                self._recent_cmds.append(_command_key(command))
                if len(self._recent_cmds) > 5:
                    self._recent_cmds.pop(0)
                run_len = 1
                for k in reversed(self._recent_cmds[:-1]):
                    if k == self._recent_cmds[-1]:
                        run_len += 1
                    else:
                        break
                if run_len >= REPEAT_WARN_AT:
                    combined += _stuck_note(run_len)
                    self._emit(
                        {
                            "type": "stuck",
                            "step": step,
                            "command": command,
                            "run_len": run_len,
                        }
                    )

                # File-level loop: the same file read/parsed across many recent
                # commands (even with different variable names / flags) signals the
                # agent is stuck on a data-format problem rather than progressing.
                self._recent_paths.append(_paths(command))
                if len(self._recent_paths) > 8:
                    self._recent_paths.pop(0)
                recent_path_counts = Counter(
                    p for ps in self._recent_paths for p in ps
                )
                hot = [
                    p
                    for p, n in recent_path_counts.items()
                    if n >= 5 and n / max(1, len(self._recent_paths)) >= 0.5
                ]
                if hot and run_len < REPEAT_WARN_AT and step - self._last_file_warn_step >= 4:
                    combined += _stuck_file_note(hot)
                    self._last_file_warn_step = step
                    self._emit(
                        {
                            "type": "stuck",
                            "step": step,
                            "command": command,
                            "files": sorted(set(hot)),
                        }
                    )

                self._emit(
                    {
                        "type": "observation",
                        "step": step,
                        "command": command,
                        "stdout": cmd_res.stdout,
                        "stderr": cmd_res.stderr,
                        "exit_code": cmd_res.exit_code,
                        "duration_ms": cmd_res.duration_ms,
                        "timed_out": cmd_res.timed_out,
                    }
                )

                history.append({"role": "assistant", "content": resp.text})
                history.append(
                    {
                        "role": "user",
                        "content": observation_message(
                            command, combined, cmd_res.exit_code
                        ),
                    }
                )
                result.steps = step

            if step >= self.max_steps and not result.final_summary:
                result.error = f"agent reached max_steps ({self.max_steps}) without finishing"
        except Exception as e:  # noqa: BLE001 - surface any failure in the result
            result.error = f"{type(e).__name__}: {e}"

        result.duration_sec = round(time.perf_counter() - t0, 2)
        result.tokens = {"input": tokens["input"], "output": tokens["output"], "total": tokens["input"] + tokens["output"]}
        # Status/reward are assigned by the harness after verification.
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


def nudge() -> str:
    return (
        'Respond with a single JSON object: {"thought": "...", "action": "run", '
        '"command": "..."} or {"thought": "...", "action": "finish", "summary": "..."}.'
    )
