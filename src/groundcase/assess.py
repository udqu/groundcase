"""Assessments (reproducible snapshots) and decisions (human only).

An *assessment* freezes everything a reviewer needs: the system commit, the requirements
fingerprint, the evidence records used (by hash), every gap, and any validated agent
findings with the skill and model that produced them. It recommends nothing and
authorises nothing.

A *decision* is the accountable engineer's answer to an assessment. Groundcase records
it only from an interactive terminal, and it pins the assessment by hash, so editing
the assessment afterwards is detected by ``groundcase check``.
"""
from __future__ import annotations

import getpass
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, evidence
from .config import Case
from .findings import validate as validate_findings
from .report import markdown
from .trace import Trace

DISCLAIMER = ("This assessment collects evidence and gaps for human review. It is not a "
              "certification, a safety approval or a release authorisation.")
DECISIONS = ("accept", "accept-with-conditions", "reject", "defer")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _unique(folder: Path, base: str) -> str:
    name, n = base, 1
    while (folder / f"{name}.json").exists():
        n += 1
        name = f"{base}-{n}"
    return name


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def create(case: Case, trace: Trace, findings_files: list[Path], title: str | None,
           assumptions: list[str]) -> Path:
    ev_ids = {r["id"] for r in evidence.load_all(case)}
    findings = []
    for f in findings_files:
        doc = json.loads(f.read_text())
        errs = validate_findings(doc, trace, ev_ids)
        if errs:
            raise ValueError(f"{f}: findings rejected:\n  " + "\n  ".join(errs))
        findings.append({"file": str(f), "sha256": _sha(f), **doc})

    aid = _unique(case.assessments_dir, f"AS-{_now().strftime('%Y%m%dT%H%M%SZ')}")
    rec = {
        "schema": "groundcase/assessment/v1",
        "id": aid, "title": title or f"Assessment of {trace.system}",
        "created": _now().isoformat(), "groundcase": __version__,
        "disclaimer": DISCLAIMER,
        "system": {"name": trace.system, "commit": trace.head, "dirty_paths": trace.dirty_paths},
        "requirements_fingerprint": trace.requirements_fingerprint,
        "evidence_used": [{"id": e, "sha256": _sha(case.evidence_dir / f"{e}.json")}
                          for e in trace.evidence_used],
        "assumptions": assumptions,
        "summary": trace.summary(),
        "statuses": [{"uid": s.uid, "status": s.status, "methods": s.methods}
                     for s in trace.statuses],
        "gaps": [{"id": g.id, "severity": g.severity, "message": g.message} for g in trace.gaps],
        "findings": findings,
    }
    case.assessments_dir.mkdir(parents=True, exist_ok=True)
    p = case.assessments_dir / f"{aid}.json"
    p.write_text(json.dumps(rec, indent=2) + "\n")
    (case.assessments_dir / f"{aid}.md").write_text(render(rec, trace))
    return p


def render(rec: dict, trace: Trace) -> str:
    out = [f"# {rec['title']}", "", f"> {rec['disclaimer']}", "",
           f"- Assessment `{rec['id']}`, created {rec['created']}, Groundcase {rec['groundcase']}"]
    if rec["assumptions"]:
        out += ["", "## Assumptions", ""] + [f"- {a}" for a in rec["assumptions"]]
    body = markdown(trace).split("\n", 1)[1]          # drop the report's own title
    out += [body]
    for doc in rec["findings"]:
        pb = doc["produced_by"]
        out += ["", f"## Findings: {pb['skill']} {pb['skill_version']} ({pb['model']})", ""]
        if doc.get("scope"):
            out += [f"Scope: {doc['scope']}", ""]
        for f in doc["findings"]:
            cites = ", ".join(f"{e['type']}:`{e['ref']}`" for e in f["evidence"])
            out += [f"### {f['id']} [{f['severity']}] {f['title']}", "",
                    f"{f['claim']}", "",
                    f"- Subjects: {', '.join(f['subjects']) or '—'}",
                    f"- Evidence: {cites}",
                    f"- Challenge: {f['challenge']['status']}: {f['challenge']['note']}"]
            if f.get("recommendation"):
                out.append(f"- Recommendation: {f['recommendation']}")
            out.append("")
    out += ["", "## Decision", "",
            "None recorded. Only an accountable engineer can record one, with "
            f"`groundcase decide {rec['id']}` in an interactive terminal."]
    return "\n".join(out) + "\n"


def decide(case: Case, assessment_id: str) -> Path:
    """Record a human decision. Refuses to run without an interactive terminal."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise PermissionError("decisions are recorded only from an interactive terminal, by the "
                              "accountable engineer; agents and scripts cannot record them")
    ap = case.assessments_dir / f"{assessment_id}.json"
    if not ap.exists():
        raise FileNotFoundError(f"no assessment {assessment_id}")
    rec = json.loads(ap.read_text())
    s = rec["summary"]
    print(f"{rec['title']} ({assessment_id})\n  commit {rec['system']['commit']}\n"
          f"  gaps: {s['gaps_by_severity']}\n  status: {s['by_status']}\n\n{rec['disclaimer']}\n")
    name = input("Your name: ").strip()
    role = input("Your role (e.g. safety engineer, technical authority): ").strip()
    choice = ""
    while choice not in DECISIONS:
        choice = input(f"Decision [{'/'.join(DECISIONS)}]: ").strip()
    conditions = input("Conditions (blank if none): ").strip() if choice == "accept-with-conditions" else ""
    rationale = ""
    while not rationale:
        rationale = input("Rationale (required): ").strip()
    if not name or not role:
        raise ValueError("name and role are required")
    d = {
        "schema": "groundcase/decision/v1",
        "id": _unique(case.decisions_dir, f"D-{_now().strftime('%Y%m%dT%H%M%SZ')}"),
        "assessment": assessment_id, "assessment_sha256": _sha(ap),
        "decided_by": name, "role": role, "os_user": getpass.getuser(),
        "decision": choice, "conditions": conditions, "rationale": rationale,
        "created": _now().isoformat(),
    }
    case.decisions_dir.mkdir(parents=True, exist_ok=True)
    p = case.decisions_dir / f"{d['id']}.json"
    p.write_text(json.dumps(d, indent=2) + "\n")
    return p


def check(case: Case) -> list[str]:
    """Integrity problems across the case: evidence, assessments and decisions."""
    problems = []
    for rec in evidence.load_all(case):
        problems += [f"{rec['id']}: {b}" for b in evidence.verify_integrity(case, rec)]
    for ap in sorted(case.assessments_dir.glob("AS-*.json")) if case.assessments_dir.is_dir() else []:
        a = json.loads(ap.read_text())
        for e in a["evidence_used"]:
            ep = case.evidence_dir / f"{e['id']}.json"
            if not ep.exists():
                problems.append(f"{a['id']}: evidence {e['id']} is missing")
            elif _sha(ep) != e["sha256"]:
                problems.append(f"{a['id']}: evidence {e['id']} changed after the assessment")
    for dp in sorted(case.decisions_dir.glob("D-*.json")) if case.decisions_dir.is_dir() else []:
        d = json.loads(dp.read_text())
        ap = case.assessments_dir / f"{d['assessment']}.json"
        if not ap.exists():
            problems.append(f"{d['id']}: assessment {d['assessment']} is missing")
        elif _sha(ap) != d["assessment_sha256"]:
            problems.append(f"{d['id']}: assessment {d['assessment']} was modified after the decision")
    return problems
