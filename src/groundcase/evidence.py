"""Evidence records: what was run, on which exact system state, and what came out.

Every record pins the commit and the uncommitted files of the system at the time, the
requirements fingerprint, the command and the environment, and keeps the raw output
next to it with its sha256. *Executed* evidence was produced by Groundcase itself.
*Imported* evidence was produced elsewhere; its system state is unknown, so the trace
engine never treats it as fully trustworthy. *Recorded* evidence is a human-reviewed
analysis or inspection, with the reviewer's artefacts attached.
"""
from __future__ import annotations

import hashlib
import json
import platform
import shlex
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, git
from .adapters import pytest_links, strictdoc
from .config import Case
from .schemas import validate

SCHEMA = "groundcase/evidence/v1"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _created() -> str:
    """Creation time with microseconds: records made within one second (IDs share the second)
    must still sort in the order they were made."""
    return datetime.now(timezone.utc).isoformat()


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _new_id(case: Case, suffix: str) -> str:
    base = f"EV-{_now().strftime('%Y%m%dT%H%M%SZ')}-{suffix}"
    eid, n = base, 1
    while (case.evidence_dir / f"{eid}.json").exists():
        n += 1
        eid = f"{base}-{n}"
    return eid


def _system_state(case: Case) -> dict:
    root = case.system_root
    if not git.is_repo(root):
        return {"name": case.system_name, "commit": None, "dirty_paths": [], "vcs": None}
    dirty = git.dirty_paths(root)
    return {"name": case.system_name, "commit": git.head(root), "dirty_paths": dirty,
            "dirty_sha256": {p: file_sha256(root / p) for p in dirty}, "vcs": "git"}


def file_sha256(p: Path) -> str | None:
    """Content hash of a working-tree file; None if it was deleted."""
    return _sha256(p) if p.is_file() else None


def _environment() -> dict:
    return {"python": platform.python_version(), "platform": platform.platform(),
            "groundcase": __version__}


def _write(case: Case, rec: dict) -> Path:
    validate(rec, "evidence")
    case.evidence_dir.mkdir(parents=True, exist_ok=True)
    p = case.evidence_dir / f"{rec['id']}.json"
    p.write_text(json.dumps(rec, indent=2) + "\n")
    return p


def _raw_dir(case: Case, eid: str) -> Path:
    d = case.evidence_dir / "raw" / eid
    d.mkdir(parents=True, exist_ok=True)
    return d


def _rel(case: Case, p: Path) -> str:
    return p.relative_to(case.evidence_dir).as_posix()


def run_tests(case: Case, extra_args: list[str] | None = None) -> Path:
    """Run the system's test command with JUnit output and record the result."""
    if not case.verify_command:
        raise ValueError("groundcase.toml has no [verify] command")
    eid = _new_id(case, "tests")
    raw = _raw_dir(case, eid)
    junit = raw / "junit.xml"
    state = _system_state(case)
    cmd = shlex.split(case.verify_command) + (extra_args or []) + [
        f"--junitxml={junit}", "-o", "junit_family=xunit2"]
    t0 = time.time()
    with open(raw / "output.txt", "w") as log:
        r = subprocess.run(cmd, cwd=case.system_root, stdout=log, stderr=subprocess.STDOUT,
                           timeout=case.verify_timeout_min * 60)
    if not junit.exists():
        raise RuntimeError(f"test command produced no JUnit XML (exit {r.returncode}); "
                           f"see {raw / 'output.txt'}")
    results = pytest_links.parse_junit(junit, case.system_root)
    rec = {
        "schema": SCHEMA, "id": eid, "kind": "test-run", "campaign": None,
        "created": _created(), "provenance": "executed", "system": state,
        "command": shlex.join(cmd), "exit_code": r.returncode,
        "duration_s": round(time.time() - t0, 1), "environment": _environment(),
        "requirements_fingerprint": strictdoc.fingerprint(case.requirement_paths),
        "raw": [{"path": _rel(case, junit), "sha256": _sha256(junit)},
                {"path": _rel(case, raw / "output.txt"), "sha256": _sha256(raw / "output.txt")}],
        "results": results,
    }
    return _write(case, rec)


def run_campaign(case: Case, name: str) -> Path:
    """Run a configured simulation/evaluation campaign and record its result file."""
    camp = case.campaigns.get(name)
    if camp is None:
        raise ValueError(f"unknown campaign {name!r}; configured: {', '.join(case.campaigns) or 'none'}")
    eid = _new_id(case, f"campaign-{name}")
    raw = _raw_dir(case, eid)
    state = _system_state(case)
    cmd = shlex.split(camp.command.format(out=raw))
    t0 = time.time()
    with open(raw / "output.txt", "w") as log:
        r = subprocess.run(cmd, cwd=case.system_root, stdout=log, stderr=subprocess.STDOUT)
    result_file = raw / camp.output
    if r.returncode or not result_file.exists():
        raise RuntimeError(f"campaign {name!r} failed (exit {r.returncode}); see {raw / 'output.txt'}")
    rec = {
        "schema": SCHEMA, "id": eid, "kind": "campaign", "campaign": name,
        "created": _created(), "provenance": "executed", "system": state,
        "command": shlex.join(cmd), "exit_code": r.returncode,
        "duration_s": round(time.time() - t0, 1), "environment": _environment(),
        "requirements_fingerprint": strictdoc.fingerprint(case.requirement_paths),
        "raw": [{"path": _rel(case, result_file), "sha256": _sha256(result_file)}],
        "results": json.loads(result_file.read_text()),
    }
    return _write(case, rec)


def import_campaign(case: Case, name: str, file: Path, note: str | None = None) -> Path:
    """Record a result file produced outside Groundcase.

    The producing commit is unknown, so the record keeps the file's modification time
    instead; the trace engine compares it with later commits to judge staleness.
    """
    if name not in case.campaigns:
        raise ValueError(f"unknown campaign {name!r}; configured: {', '.join(case.campaigns) or 'none'}")
    file = file.resolve()
    eid = _new_id(case, f"campaign-{name}")
    raw = _raw_dir(case, eid)
    copy = raw / file.name
    shutil.copy2(file, copy)
    produced = datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).replace(microsecond=0)
    state = _system_state(case)
    state = {"name": state["name"], "commit": None, "dirty_paths": [], "vcs": state["vcs"],
             "head_at_import": state["commit"]}
    rec = {
        "schema": SCHEMA, "id": eid, "kind": "campaign", "campaign": name,
        "created": _created(), "provenance": "imported", "system": state,
        "produced_at": produced.isoformat(), "imported_from": str(file), "note": note,
        "command": None, "exit_code": None, "duration_s": None, "environment": _environment(),
        "requirements_fingerprint": strictdoc.fingerprint(case.requirement_paths),
        "raw": [{"path": _rel(case, copy), "sha256": _sha256(copy)}],
        "results": json.loads(copy.read_text()),
    }
    return _write(case, rec)


def load_all(case: Case) -> list[dict]:
    if not case.evidence_dir.is_dir():
        return []
    recs = [json.loads(p.read_text()) for p in sorted(case.evidence_dir.glob("EV-*.json"))]
    return sorted(recs, key=lambda r: datetime.fromisoformat(r["created"]))   # by time, not by file name


def latest(records: list[dict]) -> tuple[dict | None, dict[str, dict]]:
    """The newest test run, and the newest record per campaign."""
    tests = None
    camps: dict[str, dict] = {}
    for r in records:                       # oldest first, so later ones win
        if r["kind"] == "test-run":
            tests = r
        elif r["kind"] == "campaign":
            camps[r["campaign"]] = r
    return tests, camps


def verify_integrity(case: Case, rec: dict) -> list[str]:
    """Raw files that are missing or no longer match their recorded hash."""
    bad = []
    for f in rec.get("raw", []):
        p = case.evidence_dir / f["path"]
        if not p.exists():
            bad.append(f"{f['path']}: missing")
        elif _sha256(p) != f["sha256"]:
            bad.append(f"{f['path']}: modified after it was recorded")
    return bad



MANUAL_METHODS = ("Analysis", "Inspection")
OUTCOMES = ("pass", "fail")


def statement_sha256(statement: str) -> str:
    """Hash of a requirement's statement, whitespace-insensitive: a manual record is about
    one wording of the requirement, and goes stale when the wording changes."""
    return hashlib.sha256(" ".join(statement.split()).encode()).hexdigest()


def record_manual(case: Case, uid: str, statement: str, method: str, outcome: str,
                  files: list[Path], summary: str, name: str, role: str,
                  os_user: str | None = None) -> Path:
    """Record a human-reviewed analysis or inspection of one requirement.

    The reviewer's artefacts (report, checklist, photos) are copied in and hashed, and the
    record pins the system state and the requirement's statement, like any evidence.
    Interactive use goes through ``manual.record``, which only a person at a terminal can
    run; this function is the non-interactive core.
    """
    if method not in MANUAL_METHODS:
        raise ValueError(f"method must be one of {', '.join(MANUAL_METHODS)}, not {method!r}")
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be pass or fail, not {outcome!r}")
    if not files:
        raise ValueError("attach at least one file (the report, checklist or analysis)")
    if not (summary.strip() and name.strip() and role.strip()):
        raise ValueError("summary, name and role are required")
    missing = [str(f) for f in files if not Path(f).is_file()]
    if missing:
        raise FileNotFoundError("no such file: " + ", ".join(missing))
    eid = _new_id(case, f"{method.lower()}-{uid}")
    raw = _raw_dir(case, eid)
    copies = []
    for i, f in enumerate(files):
        f = Path(f).resolve()
        dest = raw / (f.name if not (raw / f.name).exists() else f"{i}-{f.name}")
        shutil.copy2(f, dest)
        copies.append(dest)
    rec = {
        "schema": SCHEMA, "id": eid, "kind": "manual", "campaign": None,
        "created": _created(), "provenance": "recorded", "system": _system_state(case),
        "command": None, "exit_code": None, "duration_s": None, "environment": _environment(),
        "requirements_fingerprint": strictdoc.fingerprint(case.requirement_paths),
        "raw": [{"path": _rel(case, c), "sha256": _sha256(c)} for c in copies],
        "results": {"outcome": outcome},
        "subject": uid, "method": method, "subject_sha256": statement_sha256(statement),
        "summary": summary.strip(),
        "recorded_by": {"name": name.strip(), "role": role.strip(), "os_user": os_user},
    }
    return _write(case, rec)


def latest_manual(records: list[dict]) -> dict[tuple[str, str], dict]:
    """The newest manual record per (requirement, method)."""
    out: dict[tuple[str, str], dict] = {}
    for r in records:                       # oldest first, so later ones win
        if r["kind"] == "manual":
            out[(r["subject"], r["method"])] = r
    return out
