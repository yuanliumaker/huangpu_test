"""Task registry: resolves resource paths and returns task definitions."""
from __future__ import annotations

import os
from pathlib import Path

from ..tasks import LocalTask


def _tb_tasks_dir(override: str | None) -> Path:
    if override:
        return Path(override)
    project_root = Path(__file__).resolve().parents[2]
    candidates = [
        Path(os.environ.get("TB_TASKS_DIR", "")),
        project_root / "terminal-bench-2-1-main" / "tasks",
        Path("terminal-bench-2-1-main/tasks"),
        Path("../terminal-bench-2-1-main/tasks"),
        Path("../../terminal-bench-2-1-main/tasks"),
    ]
    for c in candidates:
        if str(c) and (c / "fix-git").is_dir():
            return c
    raise RuntimeError(
        "Could not locate terminal-bench tasks dir. Set TB_TASKS_DIR to the "
        "cloned repo's 'tasks' directory."
    )


def REGISTRY(tb_tasks_dir: str | None = None) -> dict[str, LocalTask]:
    tb = _tb_tasks_dir(tb_tasks_dir)
    from .fix_git import make as make_fix_git
    from .regex_log import make as make_regex_log
    from .sqlite_truncate import make as make_sqlite

    return {
        "fix-git": make_fix_git(tb),
        "sqlite-truncate": make_sqlite(tb),
        "regex-log": make_regex_log(tb),
    }
