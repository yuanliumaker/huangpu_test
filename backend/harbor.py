"""Harbor adapter stub.

The official benchmark runner is the ``harbor`` CLI
(https://github.com/harbor-framework/harbor).  Running the *published* 89-task
dataset end-to-end requires ``harbor`` + a sandbox provider (local Docker or a
cloud sandbox such as Daytona) + Harbor Hub credentials.

This module documents the integration point.  When ``harbor`` and Docker are
available, the harness can shell out to ``harbor run`` and this backend can
proxy commands into the spawned container.  It is intentionally not part of the
default (local) evaluation path.
"""
from __future__ import annotations

import shutil
import subprocess

from .base import CommandResult, Terminal


class HarborTerminal(Terminal):
    """Thin adapter over the ``harbor`` CLI (requires the CLI + a sandbox)."""

    def __init__(self, **kwargs):
        if not shutil.which("harbor"):
            raise RuntimeError(
                "harbor CLI not found. Install it with `uv tool install harbor` "
                "(or `pip install harbor`) and configure a sandbox provider."
            )
        self._kwargs = kwargs

    def run(self, command: str, cwd: str | None = None, timeout: float = 120.0) -> CommandResult:
        # Harbor's programmatic agent interface is the correct integration;
        # this shell-out path is a documented fallback only.
        proc = subprocess.run(
            ["harbor", "run-command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return CommandResult(
            command=command,
            stdout=proc.stdout,
            stderr=proc.stderr,
            exit_code=proc.returncode,
        )

    def close(self) -> None:
        return
