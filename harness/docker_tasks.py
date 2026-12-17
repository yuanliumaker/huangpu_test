"""Load the *real* terminal-bench tasks (the 89 Docker-container tasks).

Unlike ``harness.local_tasks`` (which adapts 3 tasks to run on the local
filesystem), this module reads the published task directories directly:

    <task>/task.toml          -> metadata + docker image + timeouts
    <task>/instruction.md     -> the instruction the agent receives
    <task>/environment/       -> Dockerfile + setup.sh + resources (image build)
    <task>/tests/test.sh      -> verifier (writes /logs/verifier/reward.txt)
    <task>/solution/solve.sh  -> reference solution

It requires a running Docker daemon to *execute* the task; loading and
inspection work without Docker.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class DockerTask:
    name: str            # directory name, e.g. "fix-git"
    task_id: str         # "terminal-bench/fix-git"
    title: str
    category: str
    difficulty: str
    instruction: str
    task_dir: Path
    docker_image: str | None
    workdir: str         # working directory the agent runs in (from Dockerfile)
    agent_timeout: float
    verifier_timeout: float
    build_timeout: float
    source: str


def _parse_workdir(dockerfile: Path) -> str:
    workdir = "/app"
    try:
        for line in dockerfile.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*WORKDIR\s+(\S+)", line)
            if m:
                workdir = m.group(1)
    except OSError:
        pass
    return workdir


def load_docker_task(task_dir: Path) -> DockerTask:
    task_dir = task_dir.resolve()
    toml_path = task_dir / "task.toml"
    if not toml_path.exists():
        raise FileNotFoundError(f"{task_dir} has no task.toml")

    data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    task = data.get("task", {})
    meta = data.get("metadata", {})
    env = data.get("environment", {})
    agent = data.get("agent", {})
    verifier = data.get("verifier", {})

    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8").strip()

    return DockerTask(
        name=task_dir.name,
        task_id=task.get("name", f"terminal-bench/{task_dir.name}"),
        title=task.get("description", task_dir.name),
        category=meta.get("category", "unknown"),
        difficulty=meta.get("difficulty", "unknown"),
        instruction=instruction,
        task_dir=task_dir,
        docker_image=env.get("docker_image"),
        workdir=_parse_workdir(task_dir / "environment" / "Dockerfile"),
        agent_timeout=float(agent.get("timeout_sec", 900.0)),
        verifier_timeout=float(verifier.get("timeout_sec", 900.0)),
        build_timeout=float(env.get("build_timeout_sec", 600.0)),
        source=task.get("name", task_dir.name),
    )


def list_docker_tasks(tasks_dir: Path) -> list[str]:
    """Return the names of all real task directories under ``tasks_dir``."""
    if not tasks_dir.is_dir():
        return []
    return sorted(
        d.name for d in tasks_dir.iterdir() if d.is_dir() and (d / "task.toml").exists()
    )


def default_tasks_dir() -> Path:
    from pathlib import Path as _P

    root = _P(__file__).resolve().parent.parent
    return root / "terminal-bench-2-1-main" / "tasks"
