"""Locally-runnable adaptations of published terminal-bench 2.1 tasks.

Each task faithfully reproduces the published task's *evaluation semantics*
(what the agent must do, and the exact 0/1 verifier that scores it), adapted
to run on the local filesystem instead of inside a Docker container:

* ``fix-git``       -> terminal-bench/fix-git           (git reflog recovery)
* ``sqlite-truncate`` -> terminal-bench/sqlite-db-truncate (binary recovery)
* ``regex-log``     -> terminal-bench/regex-log         (regex construction)

The verifiers mirror the benchmark's ``tests/test_outputs.py`` checks exactly;
resource files (patch files, truncated database) are copied from the cloned
terminal-bench repo so the ground truth stays identical to the published task.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

VerifyFn = Callable[[Path], tuple[bool, str]]  # (passed, message)


@dataclass
class LocalTask:
    name: str
    title: str
    category: str
    difficulty: str
    instruction: str
    setup: Callable[[Path], None]
    verify: VerifyFn
    oracle_commands: list[str]
    agent_timeout: float = 600.0
    source: str = ""  # the terminal-bench task this adapts


def load_tasks(tb_tasks_dir: str | None = None) -> list[LocalTask]:
    """Import and return all locally-runnable tasks."""
    from .local_tasks import REGISTRY

    registry = REGISTRY(tb_tasks_dir)
    return [
        registry["fix-git"],
        registry["sqlite-truncate"],
        registry["regex-log"],
    ]
