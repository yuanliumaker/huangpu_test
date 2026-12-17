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

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

# Tasks that need a GPU (or are deep-learning training/inference) and are
# infeasible / extremely slow on a CPU-only laptop.  terminal-bench 2.1 marks
# every task `gpus = 0` in task.toml (it ships CPU-only PyTorch wheels), so
# "GPU-ness" is inferred from the task's model/training nature, not its TOML.
# Override with the TB_SKIP_TASKS env var (comma-separated) if needed.
GPU_TASKS: frozenset[str] = frozenset(
    {
        "bn-fit-modify",              # batch-norm fitting on a training dataset
        "caffe-cifar-10",             # Caffe training on CIFAR-10
        "gpt2-codegolf",              # GPT-2 model inference
        "hf-model-inference",         # HuggingFace model inference
        "mteb-leaderboard",           # MTEB embedding-model evaluation
        "mteb-retrieve",              # MTEB embedding-model retrieval
        "pytorch-model-recovery",     # PyTorch model recovery
        "torch-pipeline-parallelism", # PyTorch pipeline parallelism
        "train-fasttext",             # fastText training
    }
)


def gpu_tasks() -> frozenset[str]:
    """Return the set of GPU / deep-learning task names to skip."""
    env = os.environ.get("TB_SKIP_TASKS", "").strip()
    if env:
        return frozenset(t.strip() for t in env.split(",") if t.strip())
    return GPU_TASKS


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


def list_docker_task_meta(tasks_dir: Path) -> list[dict]:
    """Return lightweight metadata for every real task (no instruction/Dockerfile).

    Reads only ``task.toml`` so it is cheap enough to serve on every dashboard
    poll. Includes a ``gpu`` flag (from the GPU_TASKS blacklist) so the UI can
    mark the 9 deep-learning tasks that are skipped on a CPU-only laptop.
    """
    out: list[dict] = []
    if not tasks_dir.is_dir():
        return out
    skip = gpu_tasks()
    for d in sorted(tasks_dir.iterdir()):
        toml_path = d / "task.toml"
        if not d.is_dir() or not toml_path.exists():
            continue
        try:
            data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            continue
        task = data.get("task", {})
        meta = data.get("metadata", {})
        env = data.get("environment", {})
        name = d.name
        out.append(
            {
                "name": name,
                "title": task.get("description", name),
                "category": meta.get("category", "unknown"),
                "difficulty": meta.get("difficulty", "unknown"),
                "docker_image": env.get("docker_image"),
                "gpu": name in skip,
                "source": task.get("name", name),
            }
        )
    return out
