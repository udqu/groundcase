"""Validate findings written by agent skills.

A finding is accepted only if every citation in it resolves to something that exists
right now: a requirement or hazard ID, a file and line range, a test, an evidence record,
or a gap that the trace engine currently reports. This is what keeps a skill's output
an engineering review and not an opinion.
"""
from __future__ import annotations

from .schemas import errors as schema_errors
from .trace import Trace, item_by_uid, resolve_file_ref

CITES_ARTEFACT = {"file", "test", "evidence", "gap"}


def validate(doc: dict, trace: Trace, evidence_ids: set[str]) -> list[str]:
    errs = schema_errors(doc, "findings")
    if errs:
        return errs
    items = item_by_uid(trace)
    tests = {t.nodeid for t in trace.tests}
    gaps = {g.id for g in trace.gaps}
    seen = set()
    for f in doc["findings"]:
        fid = f["id"]
        if fid in seen:
            errs.append(f"{fid}: duplicate finding ID")
        seen.add(fid)
        for s in f["subjects"]:
            if s not in items:
                errs.append(f"{fid}: subject {s!r} is not a requirement or hazard ID")
        if not f["subjects"] and f["category"] != "missing-requirement":
            errs.append(f"{fid}: no subjects (only a missing-requirement finding may have none)")
        if not any(e["type"] in CITES_ARTEFACT for e in f["evidence"]):
            errs.append(f"{fid}: cites only requirement IDs; cite at least one file, test, "
                        "evidence record or gap that supports the claim")
        for e in f["evidence"]:
            t, ref = e["type"], e["ref"]
            if "quote" in e and t != "file":
                errs.append(f"{fid}: a quote is only checked on file citations, not on {t} {ref!r}")
            if t == "item" and ref not in items:
                errs.append(f"{fid}: item {ref!r} does not exist")
            elif t == "test" and ref.split("[")[0] not in tests:
                errs.append(f"{fid}: test {ref!r} not found (use path::function)")
            elif t == "evidence" and ref not in evidence_ids:
                errs.append(f"{fid}: evidence record {ref!r} not found")
            elif t == "gap" and ref not in gaps:
                errs.append(f"{fid}: gap {ref!r} is not reported by the current trace")
            elif t == "file":
                msg = resolve_file_ref(trace, ref, e.get("quote"))
                if msg:
                    errs.append(f"{fid}: {msg}")
    return errs
