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
import os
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


# Docker Hub is unreachable on some networks (e.g. mainland China); these
# mirrors proxy it.  Ordered by preference; override with TB_DOCKER_MIRRORS
# (comma-separated).  Each mirror is tried in turn until a pull succeeds.
_DEFAULT_MIRRORS = [
    "docker.1ms.run",
    "hub.rat.dev",
    "docker.xuanyuan.me",
    "docker.m.daocloud.io",
]


def _mirrors() -> list[str]:
    env = os.environ.get("TB_DOCKER_MIRRORS", "").strip()
    if env:
        return [m.strip().rstrip("/") for m in env.split(",") if m.strip()]
    return _DEFAULT_MIRRORS


def _pull_with_retry(image: str, timeout: float, retries: int = 2) -> subprocess.CompletedProcess | None:
    """Pull *image*, retrying transient failures; return None if it never succeeds.

    Registry mirrors are intermittently slow/unreachable on this network, so a
    single failed pull is not conclusive.  "not found" errors (the image simply
    does not exist on that registry) are NOT retried.
    """
    not_found = ("not found", "manifest unknown", "404", "no such image", "does not exist")
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(2.0 * attempt)
        proc = _docker("pull", image, check=False, timeout=timeout)
        if proc.returncode == 0:
            return proc
        err = (proc.stderr or "").strip().lower()
        if any(k in err for k in not_found):
            return None
        print(f"      pull failed ({attempt + 1}/{retries + 1}): {(proc.stderr or '').strip()[:120]}")
    return None


def _pull_or_build(task: DockerTask, build: bool) -> tuple[str, list[str]]:
    """Ensure the task image exists.

    Returns ``(image_name, cleanup_tags)`` where ``cleanup_tags`` are extra
    tags pointing at the same image, so the caller can free disk by removing
    them after the run.
    """
    tag = f"tb-{task.name}:local"
    cleanup: list[str] = []
    if not build and task.docker_image:
        image = task.docker_image
        # Already present locally? Use it without touching the network.
        if _docker("image", "inspect", image, check=False, timeout=30).returncode == 0:
            return image, cleanup
        # Try registry mirrors first (Docker Hub itself is often unreachable).
        for m in _mirrors():
            mirrored = f"{m}/{image}"
            print(f"    pulling {mirrored} ...")
            r = _pull_with_retry(mirrored, max(task.build_timeout, 1800.0))
            if r is not None:
                _docker("tag", mirrored, image, check=False)
                cleanup.append(mirrored)
                return image, cleanup
        # Direct pull as a last resort (works if the daemon has a mirror set).
        print(f"    pulling {image} ...")
        r = _pull_with_retry(image, max(task.build_timeout, 1800.0))
        if r is not None:
            return image, cleanup
        print("    pull failed (all registries), falling back to build")
    env_dir = task.task_dir / "environment"
    dockerfile = env_dir / "Dockerfile"
    if not dockerfile.exists():
        raise DockerError(f"no Dockerfile for task {task.name} and no pullable image")
    print(f"    building image {tag} from {dockerfile} ...")
    _docker("build", "-t", tag, "-f", str(dockerfile), str(env_dir), timeout=task.build_timeout)
    return tag, cleanup


def run_docker_task(
    task: DockerTask,
    mode: str = "llm",
    model: str | None = None,
    max_steps: int = 60,
    command_timeout: float = 300.0,
    build: bool = False,
    cleanup_image: bool = True,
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
    cleanup_tags: list[str] = []
    agent = None
    try:
        image, cleanup_tags = _pull_or_build(task, build)

        # Start the container, keep it alive; copy verifier + solution in.
        # Use --network host: the Docker bridge NAT throttles outbound traffic
        # on this host (measured ~38 KB/s vs ~300 KB/s on the host network),
        # which stalls apt-get / git clone / uv inside the task containers and
        # causes verifier timeouts on tasks that download toolchains.
        _docker("run", "-d", "--network", "host", "--name", container, image, "tail", "-f", "/dev/null")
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
        # 保留 agent 已记录的 steps/tokens/final_summary，仅标记 error，
        # 避免 verifier 超时等异常把 agent 轨迹信息清零。
        result.status = "error"
        result.error = f"{type(e).__name__}: {e}"
        verifier_message = f"harness error: {e}"
        trace.emit({"type": "verification", "reward": 0, "passed": False, "message": verifier_message})
    finally:
        # Clean up the container regardless of outcome.
        _docker("rm", "-f", container, check=False, timeout=60)
        # Free the task image unless the caller wants to keep it (disk is the
        # binding constraint when running many tasks on a small machine).
        if cleanup_image and image:
            for t in [image, *cleanup_tags]:
                _docker("rmi", "-f", t, check=False, timeout=120)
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
