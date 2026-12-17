"""Pluggable terminal backends.

A *Terminal* is the only thing the agent needs to execute commands.  Different
backends implement the same interface over different execution substrates:

* ``LocalBashTerminal`` -- runs commands through the host bash (Linux/macOS
  system shell, or Git Bash on Windows; no Docker required).  This is the
  default and what the curated local tasks use.
* ``DockerTerminal`` -- runs commands inside a task's Docker container
  (requires Docker; used to run the *real* 89 terminal-bench tasks).
* ``HarborTerminal`` -- thin adapter over the ``harbor`` CLI for the official
  benchmark runner (requires ``harbor`` + a sandbox provider).

Keeping the interface identical means the agent, harness, frontend and report
are completely agnostic to which substrate is executing the commands.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass
class CommandResult:
    """The result of running a single command in a terminal."""

    command: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    duration_ms: int = 0
    timed_out: bool = False
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    def combined(self, limit: int = 30000) -> str:
        """Human/LLM readable combined output, truncated to ``limit`` chars.

        Truncation keeps both the head and the tail of the output instead of
        dropping the tail: the tail usually carries the decisive result (the
        final error line or the "done" line), while the middle is typically
        long progress output of little value.  A reasoning LLM spends far less
        time on a head+tail slice than on a head-only slice that cut off the
        outcome, which is what caused multi-minute timeouts on install-heavy
        tasks.
        """
        parts: list[str] = []
        if self.stdout:
            parts.append(self.stdout)
        if self.stderr:
            parts.append(("STDERR:\n" if self.stdout else "") + self.stderr)
        text = "\n".join(parts).rstrip()
        if len(text) > limit:
            head = int(limit * 0.6)
            tail = limit - head
            omitted = len(text) - limit
            text = (
                text[:head]
                + f"\n...[truncated {omitted} chars in the middle]...\n"
                + text[-tail:]
            )
        return text


@runtime_checkable
class Terminal(Protocol):
    """Minimal terminal interface consumed by the agent."""

    def run(self, command: str, cwd: str | None = None, timeout: float = 120.0) -> CommandResult:
        """Execute ``command`` in ``cwd`` and return the result."""
        ...

    def close(self) -> None:
        """Release any resources held by the terminal."""
        ...
