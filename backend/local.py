"""Local terminal backend: executes commands through the host bash shell.

terminal-bench tasks assume a Linux-like shell (``ls``, ``cat``, ``grep``,
``python``, ``git``, ...).  We execute every command with ``bash -c`` while
keeping the process working directory set to the task's sandbox directory:

* on Linux/macOS we use the system ``bash``;
* on Windows we use Git Bash (which ships a full MSYS2/GNU coreutils userland).

The sandbox directory is shared: files the agent writes with ``cat > x``,
``python ...`` or ``git`` are visible to the verifier (which runs in the same
directory), and vice-versa.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

from .base import CommandResult, Terminal

# Git Bash shipped with Git for Windows.  Fall back to PATH lookup if the
# canonical install location differs.
_BASH_CANDIDATES = [
    r"E:\Git\Git\bin\bash.exe",
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\bin\bash.exe",
]


def _find_bash() -> str:
    # On Linux/macOS the host shell is bash; resolve it from PATH first.
    if sys.platform != "win32":
        found = shutil.which("bash")
        if found:
            return found
    # On Windows, prefer the Git Bash install locations (PATH usually lacks it).
    for p in _BASH_CANDIDATES:
        if os.path.isfile(p):
            return p
    found = shutil.which("bash")
    if found:
        return found
    raise RuntimeError(
        "bash not found. On Windows install Git for Windows; on Linux/macOS "
        "ensure bash is on PATH, or set the terminal backend to a different substrate."
    )


# Prepend silent shims so both ``python`` and ``python3`` always resolve,
# whichever of them the host actually ships:
#   - Git Bash on Windows typically has ``python`` but not ``python3``;
#   - Ubuntu Linux typically has ``python3`` but not ``python``.
# This keeps Linux-oriented agents (which may use either name) working on both.
_SHELL_PRELUDE = (
    "command -v python3 >/dev/null 2>&1 || python3() { python \"$@\"; }\n"
    "command -v python  >/dev/null 2>&1 || python()  { python3 \"$@\"; }\n"
)


class LocalBashTerminal(Terminal):
    """Runs commands via Git Bash in a persistent working directory."""

    def __init__(self, bash_path: str | None = None, default_cwd: str | None = None):
        self._bash = bash_path or _find_bash()
        self.default_cwd = default_cwd
        self._closed = False

    def run(
        self, command: str, cwd: str | None = None, timeout: float = 120.0
    ) -> CommandResult:
        if self._closed:
            raise RuntimeError("terminal is closed")
        workdir = cwd or self.default_cwd
        start = time.perf_counter()
        timed_out = False
        stdout, stderr, exit_code = "", "", -1
        try:
            # ``-c`` (non-login, non-interactive) preserves the inherited cwd.
            proc = subprocess.run(
                [self._bash, "-c", _SHELL_PRELUDE + command],
                cwd=workdir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env={**os.environ, "PAGER": "cat", "GIT_PAGER": "cat", "TERM": "dumb"},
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
            stderr = f"terminal backend error: {e}"
            exit_code = 127
        duration_ms = int((time.perf_counter() - start) * 1000)
        return CommandResult(
            command=command,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=duration_ms,
            timed_out=timed_out,
        )

    def close(self) -> None:
        self._closed = True
