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


def _configure_mirrors(container: str) -> None:
    """Point apt + pip at fast domestic mirrors inside the task container.

    The host can reach github.com / archive.ubuntu.com / astral.sh but only at
    ~37-44 KB/s, while mirrors.tuna.tsinghua.edu.cn serves 2.5+ MB/s.  Several
    verifiers (cobol-modernization, compile-compcert, adaptive-rejection-sampler,
    constraints-scheduling) apt-get/pip/uv install toolchains on first run and
    time out at the slow speed.  This is best-effort and must never change the
    task's *initial state* semantics — it only redirects package download URLs.
    """
    apt_script = (
        "for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.list "
        "/etc/apt/sources.list.d/*.sources /etc/apt/sources.list.d/*.deb822; do "
        "  [ -f \"$f\" ] || continue; "
        "  sed -i 's|archive.ubuntu.com|mirrors.tuna.tsinghua.edu.cn|g; "
        "s|security.ubuntu.com|mirrors.tuna.tsinghua.edu.cn|g; "
        "s|ports.ubuntu.com|mirrors.tuna.tsinghua.edu.cn|g; "
        "s|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; "
        "s|http://|https://|g' \"$f\" 2>/dev/null || true; "
        "done"
    )
    _docker("exec", "-u", "0", container, "bash", "-lc", apt_script, check=False, timeout=60)
    # A verifier's `apt-get install a b` aborts the WHOLE transaction if a single
    # package 404s from the mirror — e.g. Debian bullseye-security is EOL and
    # Tsinghua's index still lists package versions that were rotated out, so
    # `curl`/`libcurl4` 404 and take `sshpass` down with them.  Fix-Missing lets
    # the rest install; Check-Valid-Until ignores the stale EOL Release file.
    _docker(
        "exec", "-u", "0", container, "bash", "-lc",
        "printf 'APT::Get::Fix-Missing \"true\";\\nAcquire::Check-Valid-Until \"false\";\\n' "
        "> /etc/apt/apt.conf.d/99-mirrors-fix",
        check=False, timeout=30,
    )
    # Copy the host's uv/uvx binaries into the container.  Every verifier does
    # `curl astral.sh/uv/install.sh | sh`, which then downloads the uv binary
    # from github at ~28 KB/s and blows the 900-1200s verifier timeout.  The
    # host's uv is already on local disk, so `docker cp` sidesteps the download
    # entirely and — crucially — works on minimal images with *no* python/pip
    # (compile-compcert, adaptive-rejection-sampler), where `pip install uv`
    # cannot.  We touch /tmp/uv_preinstalled so _verify() injects
    # UV_DOWNLOAD_URL=http://127.0.0.1:1 and the verifier's install.sh fails
    # fast instead of re-downloading uv from github.
    host_uv = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
    host_uvx = shutil.which("uvx") or os.path.expanduser("~/.local/bin/uvx")
    if os.path.exists(host_uv):
        _docker("cp", host_uv, f"{container}:/usr/local/bin/uv", check=False, timeout=180)
        _docker("exec", "-u", "0", container, "chmod", "+x", "/usr/local/bin/uv", check=False, timeout=30)
        if os.path.exists(host_uvx):
            _docker("cp", host_uvx, f"{container}:/usr/local/bin/uvx", check=False, timeout=180)
        else:
            _docker("exec", "-u", "0", container, "ln", "-sf", "/usr/local/bin/uv", "/usr/local/bin/uvx", check=False, timeout=30)
        _docker("exec", "-u", "0", container, "chmod", "+x", "/usr/local/bin/uvx", check=False, timeout=30)
        _docker("exec", "-u", "0", container, "touch", "/tmp/uv_preinstalled", check=False, timeout=30)
    # pip -> Tsinghua PyPI.  This is now a fallback for images where the copied
    # uv binary cannot run (e.g. musl/Alpine); --break-system-packages is needed
    # on Ubuntu 24.04 (PEP 668 externally-managed python3-pip).
    pip_script = (
        "mkdir -p /root/.config/pip /root/.pip /root/.local/bin; "
        "printf '[global]\\nindex-url = https://pypi.tuna.tsinghua.edu.cn/simple\\n' "
        "> /root/.config/pip/pip.conf; "
        "cp /root/.config/pip/pip.conf /root/.pip/pip.conf 2>/dev/null || true; "
        "if (python3 -m pip --version >/dev/null 2>&1); then "
        "  python3 -m pip install -q --break-system-packages uv 2>/dev/null && touch /tmp/uv_preinstalled; "
        "elif (pip --version >/dev/null 2>&1); then "
        "  pip install -q --break-system-packages uv 2>/dev/null && touch /tmp/uv_preinstalled; "
        "elif (pip3 --version >/dev/null 2>&1); then "
        "  pip3 install -q --break-system-packages uv 2>/dev/null && touch /tmp/uv_preinstalled; "
        "fi; "
        # The verifier does `source $HOME/.local/bin/env` after install.sh; make
        # that succeed even though we preinstalled uv.
        "printf 'export PATH=\"$HOME/.local/bin:$PATH\"\\n' > /root/.local/bin/env 2>/dev/null || true"
    )
    _docker("exec", "-u", "0", container, "bash", "-lc", pip_script, check=False, timeout=120)


def run_docker_task(
    task: DockerTask,
    mode: str = "llm",
    model: str | None = None,
    max_steps: int = 100,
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
        # on this host (measured ~38 KB/s vs ~300 KB/s on the host network).
        # Also inject fast mirrors: the host's route to github/archive.ubuntu.com
        # is ~37-44 KB/s while Tsinghua/Aliyun mirrors serve 2.5+ MB/s; without
        # this, apt-get / pip / uv downloads stall and blow the verifier timeout.
        _docker(
            "run", "-d", "--network", "host",
            "-e", "PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple",
            "-e", "UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple",
            "-e", "HF_ENDPOINT=https://hf-mirror.com",
            "--name", container, image, "tail", "-f", "/dev/null",
        )
        _configure_mirrors(container)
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

        passed, verifier_message = _verify(container, task, run_dir)
        _save_verifier_report(container, run_dir)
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


def _verify(container: str, task: DockerTask, run_dir: Path | None = None) -> tuple[bool, str]:
    """Run the task's verifier inside the container and read the reward."""
    test_sh = "/tests/test.sh"
    # If we preinstalled uv via pip, make the verifier's `curl astral.sh/.../install.sh | sh`
    # fail fast (it would otherwise re-download the uv binary from github at ~28 KB/s)
    # and fall through to the pip-installed uvx on PATH.
    extra: list[str] = []
    if _docker("exec", container, "test", "-f", "/tmp/uv_preinstalled", check=False, timeout=30).returncode == 0:
        extra = ["-e", "UV_DOWNLOAD_URL=http://127.0.0.1:1"]
    r = _docker(
        "exec", "-w", task.workdir, *extra, container, "bash", test_sh,
        check=False,
        timeout=task.verifier_timeout,
    )
    # Preserve the *full* verifier output for failure analysis (the truncated
    # tail in verifier_message only shows the uv install lines, not the actual
    # pytest assertion failures).
    if run_dir is not None:
        full = (r.stdout or "") + "\n===STDERR===\n" + (r.stderr or "")
        try:
            (run_dir / "verifier_output.log").write_text(full, encoding="utf-8")
        except OSError:
            pass
    # Read the reward file (verifier writes 1 or 0).
    rr = _docker("exec", container, "cat", "/logs/verifier/reward.txt", check=False, timeout=30)
    reward = rr.stdout.strip() if rr.returncode == 0 else ""
    if reward == "1":
        return True, "verifier passed (reward=1)"
    if reward == "0":
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        return False, "verifier failed (reward=0): " + " | ".join(tail)[:300]
    return False, f"verifier produced no reward (exit={r.returncode}): {(r.stdout + r.stderr).strip()[:300]}"


def _save_verifier_report(container: str, run_dir: Path) -> None:
    """Copy the verifier's structured pytest report (ctrf.json) out of the container.

    The report lists every test with its pass/fail status and the assertion
    message, which is exactly what we need to diagnose a reward=0 that the agent
    otherwise reports only as "verifier failed".
    """
    rr = _docker("exec", container, "cat", "/logs/verifier/ctrf.json", check=False, timeout=30)
    if rr.returncode == 0 and rr.stdout.strip():
        try:
            (run_dir / "verifier_ctrf.json").write_text(rr.stdout, encoding="utf-8")
        except OSError:
            pass
