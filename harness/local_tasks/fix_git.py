"""Local adaptation of terminal-bench/fix-git.

Ground truth hashes are copied verbatim from the published
``tests/test_outputs.py``; the patch files are copied from the cloned
terminal-bench repo so the recovered content is byte-identical.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from ..tasks import LocalTask

ABOUT_HASH = "0273104059c6bf524e767b8847b22946"
LAYOUT_HASH = "0f879389f66640f45316e393a71c5f2f"


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout


def _md5_stripped(path: Path) -> str:
    return hashlib.md5(path.read_bytes().strip()).hexdigest()


def setup(sandbox: Path, tb_tasks: Path) -> None:
    repo = sandbox / "personal-site"
    (repo / "_includes").mkdir(parents=True, exist_ok=True)
    (repo / "_layouts").mkdir(parents=True, exist_ok=True)

    _git(repo.parent, "init", "-q", "-b", "master", str(repo))
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    # Keep line endings byte-exact (LF) like the benchmark's Linux containers,
    # otherwise Git-for-Windows would rewrite the working tree to CRLF and the
    # verifier's MD5 check would fail.
    _git(repo, "config", "core.autocrlf", "false")
    _git(repo, "config", "core.eol", "lf")

    # Initial (old) site content.
    (repo / "README.md").write_text("personal site\n", encoding="utf-8")
    (repo / "_includes" / "about.md").write_text("Old about content\n", encoding="utf-8")
    (repo / "_layouts" / "default.html").write_text(
        "<!DOCTYPE html>\n<html><body>old</body></html>\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Initial site")

    # Make the "lost" changes on a detached HEAD, then return to master.
    patch_dir = tb_tasks / "fix-git" / "environment" / "resources" / "patch_files"
    _git(repo, "checkout", "-q", "--detach", "HEAD")
    shutil.copyfile(patch_dir / "about.md", repo / "_includes" / "about.md")
    shutil.copyfile(patch_dir / "default.html", repo / "_layouts" / "default.html")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Move to Stanford")
    _git(repo, "checkout", "-q", "master")


def verify(sandbox: Path) -> tuple[bool, str]:
    repo = sandbox / "personal-site"
    about = repo / "_includes" / "about.md"
    layout = repo / "_layouts" / "default.html"
    if not about.exists() or not layout.exists():
        return False, "expected files not found in personal-site repo"
    ok_about = _md5_stripped(about) == ABOUT_HASH
    ok_layout = _md5_stripped(layout) == LAYOUT_HASH
    if ok_about and ok_layout:
        return True, "lost commit recovered and merged into master"
    details = f"about.md={'ok' if ok_about else 'WRONG'}, default.html={'ok' if ok_layout else 'WRONG'}"
    return False, f"recovered content incorrect ({details})"


def make(tb_tasks: Path) -> LocalTask:
    return LocalTask(
        name="fix-git",
        title="Fix Git: recover lost commits",
        category="software-engineering",
        difficulty="easy",
        instruction=(
            "I just made some changes to my personal site and checked out "
            "master, but now I can't find those changes. Please help me find "
            "them and merge them into master. The git repository is in the "
            "`personal-site` directory."
        ),
        setup=lambda s: setup(s, tb_tasks),
        verify=verify,
        oracle_commands=[
            "COMMIT=$(git -C personal-site reflog --all | grep 'Move to Stanford' | head -1 | awk '{print $1}')\n"
            "git -C personal-site checkout -q -b recovery-branch \"$COMMIT\"\n"
            "git -C personal-site checkout -q master\n"
            "git -C personal-site merge -q -m 'Merge recovery-branch into master' -X theirs recovery-branch",
        ],
        source="terminal-bench/fix-git",
    )
