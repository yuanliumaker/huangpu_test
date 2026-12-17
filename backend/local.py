"""Local terminal backend: executes commands through Git Bash on Windows.

terminal-bench tasks assume a Linux-like shell (``ls``, ``cat``, ``grep``,
``python``, ``git``, ...).  Git for Windows ships a full MSYS2/GNU coreutils
userland plus bash, so we execute every command with ``bash -c`` while keeping
the process working directory set to the task's sandbox directory.

The Windows filesystem is shared: files the agent writes with ``cat > x``,
``python ...`` or ``git`` are visible to the verifier (which runs in the same
sandbox directory), and vice-versa.
"""
from __future__ import annotations

import os
import shutil
import subprocess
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
    for p in _BASH_CANDIDATES:
        if os.path.isfile(p):
            return p
    found = shutil.which("bash")
    if found:
        return found
    raise RuntimeError(
        "Git Bash (bash.exe) not found. Install Git for Windows or set the "
        "terminal backend to a different substrate."
    )


# Git Bash ships with ``python`` (the Windows Python on PATH) but often has no
# ``python3`` alias, which trips up Linux-oriented agents.  Prepend a silent
# shim so ``python3`` resolves to ``python`` when the real binary is absent.
_PY3_SHIM = "command -v python3 >/dev/null 2>&1 || python3() { python \"$@\"; }\n"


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
                [self._bash, "-c", _PY3_SHIM + command],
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
