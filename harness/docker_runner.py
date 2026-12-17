"""Run a *real* terminal-bench task inside its Docker container.

Replicates Harbor's execution flow for a single task:

1. pull (or build) the task's Docker image
2. start the container and copy the verifier + solution in
3. run the agent inside the container (``docker exec``)
4. run ``tests/test.sh`` -> writes ``/logs/verifier/reward.txt`` (1/0)
5. read the reward and produce the same ``result.json`` + ``trace.jsonl`` as
   the local runner.

Requires a running Docker daemon.  Image build/pull and the verifier itself may
need internet access (the verifier installs pytest/uv on first run).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from agent import LLMClient, ReActAgent, RunResult, ScriptedAgent
from agent.trace import JsonlTrace
from backend.docker import DockerTerminal

from .docker_tasks import DockerTask
from .runner import RUNS_DIR, new_run_id


class DockerError(RuntimeError):
    pass


def _require_docker() -> str:
    d = shutil.which("docker")
    if not d:
        raise DockerError(
            "docker not found on PATH. Install Docker Desktop (or Docker Engine) "
            "and ensure the daemon is running."
        )
    return d


def _docker(*args: str, timeout: float = 600.0, check: bool = True) -> subprocess.CompletedProcess:
    _require_docker()
    proc = subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        raise DockerError(f"docker {' '.join(args[:3])}... failed: {proc.stderr.strip()[:800]}")
    return proc


def _pull_or_build(task: DockerTask, build: bool) -> str:
    """Ensure the task image exists; return its local tag."""
    tag = f"tb-{task.name}:local"
    if not build and task.docker_image:
        print(f"    pulling image {task.docker_image} ...")
        r = _docker("pull", task.docker_image, check=False, timeout=task.build_timeout)
        if r.returncode == 0:
            return task.docker_image
        print(f"    pull failed, falling back to build: {r.stderr.strip()[:200]}")
    env_dir = task.task_dir / "environment"
    dockerfile = env_dir / "Dockerfile"
    if not dockerfile.exists():
        raise DockerError(f"no Dockerfile for task {task.name} and no pullable image")
    print(f"    building image {tag} from {dockerfile} ...")
    _docker("build", "-t", tag, "-f", str(dockerfile), str(env_dir), timeout=task.build_timeout)
    return tag


def run_docker_task(
    task: DockerTask,
    mode: str = "llm",
    model: str | None = None,
    max_steps: int = 30,
    command_timeout: float = 120.0,
    build: bool = False,
    runs_dir: Path | None = None,
    run_id: str | None = None,
) -> dict:
    _require_docker()
    runs_dir = runs_dir or RUNS_DIR
    run_id = run_id or new_run_id(task.name)
    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    trace = JsonlTrace(str(run_dir / "trace.jsonl"))

    container = f"tb-{task.name}-{uuid.uuid4().hex[:8]}"
    result = RunResult(task_name=task.name)
    verifier_message = ""
    image = None
    agent = None
    try:
        image = _pull_or_build(task, build)

        # Start the container, keep it alive; copy verifier + solution in.
        _docker("run", "-d", "--name", container, image, "tail", "-f", "/dev/null")
        _docker("exec", "-u", "0", container, "mkdir", "-p", "/logs/verifier", check=False)
        tests_src = str(task.task_dir / "tests").replace("\\", "/") + "/."
        _docker("cp", tests_src, f"{container}:/tests/")
        sol = task.task_dir / "solution" / "solve.sh"
        if sol.exists():
            _docker("cp", str(sol).replace("\\", "/"), f"{container}:/solve.sh")

        terminal = DockerTerminal(container, workdir=task.workdir)

        if mode == "scripted":
            agent = ScriptedAgent(terminal, command_timeout=command_timeout, on_event=trace.emit)
            result = agent.run(
                task.instruction,
                workdir=task.workdir,
                task_name=task.name,
                commands=["bash /solve.sh"],
            )
        else:
            llm = LLMClient(model=model)
            agent = ReActAgent(
                llm, terminal, max_steps=max_steps, command_timeout=command_timeout, on_event=trace.emit
            )
            result = agent.run(task.instruction, workdir=task.workdir, task_name=task.name)

        passed, verifier_message = _verify(container, task)
        result.reward = 1 if passed else 0
        result.passed = passed
        result.status = "passed" if passed else ("error" if (result.error and not passed) else "failed")
        trace.emit(
            {"type": "verification", "reward": result.reward, "passed": passed, "message": verifier_message}
        )
    except Exception as e:  # noqa: BLE001
        result = RunResult(task_name=task.name, status="error", error=f"{type(e).__name__}: {e}")
        verifier_message = f"harness error: {e}"
        trace.emit({"type": "verification", "reward": 0, "passed": False, "message": verifier_message})
    finally:
        # Clean up the container regardless of outcome.
        _docker("rm", "-f", container, check=False, timeout=60)
        trace.close()

    model_name = (
        model
        or (getattr(getattr(agent, "llm", None), "model", "") if agent else "")
        or "scripted"
    )
    summary = {
        "run_id": run_id,
        "task": task.name,
        "title": task.title,
        "source": task.task_id,
        "category": task.category,
        "difficulty": task.difficulty,
        "mode": mode,
        "model": model_name,
        "backend": "docker",
        "image": image,
        "status": result.status,
        "reward": result.reward,
        "passed": result.passed,
        "steps": result.steps,
        "duration_sec": result.duration_sec,
        "tokens": result.tokens,
        "final_summary": result.final_summary,
        "verifier_message": verifier_message,
        "error": result.error,
        "instruction": task.instruction,
    }
    (run_dir / "result.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def _verify(container: str, task: DockerTask) -> tuple[bool, str]:
    """Run the task's verifier inside the container and read the reward."""
    test_sh = "/tests/test.sh"
    r = _docker(
        "exec", "-w", task.workdir, container, "bash", test_sh,
        check=False,
        timeout=task.verifier_timeout,
    )
    # Read the reward file (verifier writes 1 or 0).
    rr = _docker("exec", container, "cat", "/logs/verifier/reward.txt", check=False, timeout=30)
    reward = rr.stdout.strip() if rr.returncode == 0 else ""
    if reward == "1":
        return True, "verifier passed (reward=1)"
    if reward == "0":
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        return False, "verifier failed (reward=0): " + " | ".join(tail)[:300]
    return False, f"verifier produced no reward (exit={r.returncode}): {(r.stdout + r.stderr).strip()[:300]}"
