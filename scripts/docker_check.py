"""Diagnose Docker readiness for running real terminal-bench tasks.

Usage: python scripts/docker_check.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harness.docker_tasks import default_tasks_dir, list_docker_tasks  # noqa: E402


def main() -> int:
    print("== Docker readiness check ==")

    docker = shutil.which("docker")
    if not docker:
        print("[FAIL] docker CLI not found on PATH.")
        print_install_help()
        return 1
    print(f"[OK]   docker CLI: {docker}")

    r = subprocess.run(["docker", "info"], capture_output=True, text=True)
    if r.returncode != 0:
        print("[FAIL] docker daemon is not reachable.")
        print("       Start Docker Desktop and wait for it to report 'Engine running'.")
        print(r.stderr.strip()[:500])
        return 1
    print("[OK]   docker daemon is running")

    # Quick connectivity test: can we talk to a registry?
    r2 = subprocess.run(
        ["docker", "pull", "hello-world"], capture_output=True, text=True, timeout=120
    )
    print(
        f"[{'OK' if r2.returncode == 0 else 'WARN'}]   registry pull test (hello-world): "
        f"{'ok' if r2.returncode == 0 else 'failed — check network/proxy'}"
    )

    tasks_dir = default_tasks_dir()
    names = list_docker_tasks(tasks_dir) if tasks_dir.is_dir() else []
    print(f"[{'OK' if names else 'FAIL'}]   terminal-bench tasks dir: {tasks_dir}")
    print(f"       {len(names)} real tasks available")
    if names:
        print("       e.g. " + ", ".join(names[:8]) + (" ..." if len(names) > 8 else ""))

    if r.returncode == 0 and names:
        print("\nReady. Run a real task with:")
        print("  python scripts/run_eval.py --backend docker --tasks fix-git")
    return 0


def print_install_help() -> None:
    import platform

    if platform.system() == "Windows":
        print("""
Install Docker Desktop for Windows:
  1. Download from https://www.docker.com/products/docker-desktop/
  2. Install (requires admin; it will enable WSL 2 as the backend).
  3. Start Docker Desktop and wait until the whale icon says 'Engine running'.
  4. (If mounting/copying from F:\\ drive fails) open Settings -> Resources ->
     File Sharing and add F:\\, then apply & restart.

Alternatives: install Docker Engine via WSL 2 (`wsl --install` then install
docker-ce inside the distro), or use a cloud sandbox provider through Harbor.
""")
    else:
        print("""
Install Docker Engine on Linux:
  1. https://docs.docker.com/engine/install/ubuntu/  (or your distro's page).
  2. `sudo systemctl enable --now docker` and add your user to the `docker` group.
  3. Verify with `docker info`.

If Docker Hub is unreachable (common behind the GFW), either add registry
mirrors to /etc/docker/daemon.json and restart docker, or set TB_DOCKER_MIRRORS
so the runner pulls via proxy mirrors automatically.
""")


if __name__ == "__main__":
    raise SystemExit(main())
