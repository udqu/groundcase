"""The few git facts that evidence depends on. Every call runs in the system's repo."""
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path


# Generated files that never count as a change to the system (Python's bytecode
# cache appears as soon as a test or campaign imports the code).
IGNORED_PARTS = ("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache")
IGNORED_SUFFIXES = (".pyc", ".pyo")


def _generated(path: str) -> bool:
    parts = path.split("/")
    return any(p in IGNORED_PARTS for p in parts) or path.endswith(IGNORED_SUFFIXES)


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


def is_shallow(root: Path) -> bool:
    """True in a shallow clone (CI checkouts default to one), where old commits are missing."""
    try:
        return _git(root, "rev-parse", "--is-shallow-repository").strip() == "true"
    except RuntimeError:
        return False


def head(root: Path) -> str | None:
    try:
        return _git(root, "rev-parse", "HEAD").strip()
    except RuntimeError:
        return None


def dirty_paths(root: Path) -> list[str]:
    """Tracked files with uncommitted changes, plus untracked files, relative to ``root``.

    ``root`` may be a subfolder of the repository (a monorepo): git reports paths from the
    repository root, so they are filtered to the subfolder and made relative to it.
    """
    prefix = _git(root, "rev-parse", "--show-prefix").strip()
    out = _git(root, "status", "--porcelain", "--untracked-files=all", "--", ".")
    paths = []
    for line in out.splitlines():
        p = line[3:]
        if " -> " in p:            # rename: keep the new name
            p = p.split(" -> ", 1)[1]
        p = p.strip('"')
        if prefix and p.startswith(prefix):
            p = p[len(prefix):]
        paths.append(p)
    return sorted(p for p in paths if not _generated(p))


def changed_since(root: Path, commit: str) -> list[str] | None:
    """Files that differ between ``commit`` and the working tree, committed or not.

    Returns None when the commit is unknown, so callers can't mistake it for "nothing changed".
    """
    try:
        out = _git(root, "diff", "--name-only", "--relative", commit)   # relative to root
    except RuntimeError:
        return None
    files = {f for f in out.split() if not _generated(f)}
    files.update(dirty_paths(root))
    return sorted(files)


def commits_touching_since(root: Path, when: datetime, paths: list[str]) -> list[str]:
    """Commits after ``when`` that changed any of ``paths`` (newest first, one line each)."""
    out = _git(root, "log", f"--since={when.isoformat()}", "--format=%h %cI %s", "--", *paths)
    return [line for line in out.splitlines() if line.strip()]
