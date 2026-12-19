"""The few git facts that evidence depends on. Every call runs in the system's repo."""
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def is_repo(root: Path) -> bool:
    try:
        _git(root, "rev-parse", "--git-dir")
        return True
    except RuntimeError:
        return False


def head(root: Path) -> str | None:
    try:
        return _git(root, "rev-parse", "HEAD").strip()
    except RuntimeError:
        return None


def dirty_paths(root: Path) -> list[str]:
    """Tracked files with uncommitted changes, plus untracked files (repo-relative)."""
    out = _git(root, "status", "--porcelain", "--untracked-files=all")
    paths = []
    for line in out.splitlines():
        p = line[3:]
        if " -> " in p:            # rename: keep the new name
            p = p.split(" -> ", 1)[1]
        paths.append(p.strip('"'))
    return sorted(paths)


def changed_since(root: Path, commit: str) -> list[str] | None:
    """Files that differ between ``commit`` and the working tree, committed or not.

    Returns None when the commit is unknown, so callers can't mistake it for "nothing changed".
    """
    try:
        out = _git(root, "diff", "--name-only", commit)
    except RuntimeError:
        return None
    files = set(out.split())
    files.update(dirty_paths(root))
    return sorted(files)


def commits_touching_since(root: Path, when: datetime, paths: list[str]) -> list[str]:
    """Commits after ``when`` that changed any of ``paths`` (newest first, one line each)."""
    out = _git(root, "log", f"--since={when.isoformat()}", "--format=%h %cI %s", "--", *paths)
    return [line for line in out.splitlines() if line.strip()]
