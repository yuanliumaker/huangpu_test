"""Docker terminal backend (for running the *real* terminal-bench tasks).

Requires a running Docker daemon.  Each command is executed with
``docker exec -w <workdir> <container> bash -lc '<command>'``.

This backend is optional: it is used to run the 89 published terminal-bench
tasks in their own containers instead of the locally-curated subset.  See
``harness/docker_tasks.py`` for the task-definition loader that feeds it.
"""
from __future__ import annotations

import shutil
import subprocess
import time

from .base import CommandResult, Terminal


def _docker_bin() -> str:
    d = shutil.which("docker")
    if not d:
        raise RuntimeError("docker executable not found on PATH")
    return d


class DockerTerminal(Terminal):
    """Runs commands inside a named/running Docker container."""

    def __init__(self, container: str, workdir: str = "/app"):
        self._docker = _docker_bin()
        self.container = container
        self.workdir = workdir

    def run(
        self, command: str, cwd: str | None = None, timeout: float = 120.0
    ) -> CommandResult:
        start = time.perf_counter()
        wd = cwd or self.workdir
        timed_out = False
        try:
            proc = subprocess.run(
                [
                    self._docker, "exec", "-w", wd, self.container,
                    "bash", "-lc", command,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as e:
            timed_out = True
            exit_code = 124
            stdout = e.stdout or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
            stderr = f"(command timed out after {timeout}s)"
        except FileNotFoundError as e:
            stderr = f"docker backend error: {e}"
            exit_code = 127
        return CommandResult(
            command=command,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=int((time.perf_counter() - start) * 1000),
            timed_out=timed_out,
        )

    def close(self) -> None:
        # Do not stop the container; lifecycle is owned by the harness.
        return
