"""The trace engine: build the requirement-evidence graph and compute its gaps.

Everything here is deterministic. No model is involved: the same artefacts at the same
commit always give the same gaps. Agent skills interpret this output; they never
compute coverage themselves.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import criteria, evidence, git
from .adapters import pytest_links, strictdoc
from .config import Case
from .model import Item, TestLink

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}

# Per-method states, best to worst for the purpose of "is this verified?"
PASS, WEAK, FAIL, NOT_RUN, MISSING, MANUAL = "pass", "weak", "fail", "not-run", "missing", "manual"


@dataclass
class Gap:
    id: str
    code: str
    severity: str
    subject: str                      # an item UID or a test node ID
    message: str
    refs: list[str] = field(default_factory=list)
    safety_related: bool = False


@dataclass
class ReqStatus:
    uid: str
    title: str
    tier: str | None
    safety_related: bool
    status: str                       # verified|weak|partial|failing|unverified|manual
    methods: dict[str, str]           # method -> PASS/WEAK/FAIL/NOT_RUN/MISSING/MANUAL
    tests: list[str]
    criteria: list[dict]              # {"text", "passed", "detail"}


@dataclass
class Trace:
    case_dir: str
    system: str
    system_root: str
    citation_roots: list[str]
    head: str | None
    dirty_paths: list[str]
    requirements_fingerprint: str
    evidence_used: list[str]
    items: list[Item]
    tests: list[TestLink]
    statuses: list[ReqStatus]
    gaps: list[Gap]
    unlinked_tests: list[str]

    def summary(self) -> dict:
        by_status: dict[str, int] = defaultdict(int)
        for s in self.statuses:
            by_status[s.status] += 1
        by_sev: dict[str, int] = defaultdict(int)
        for g in self.gaps:
            by_sev[g.severity] += 1
        return {
            "requirements": len(self.statuses),
            "hazards": sum(i.kind == "HAZARD" for i in self.items),
            "by_status": dict(by_status),
            "gaps_by_severity": {k: by_sev.get(k, 0) for k in SEVERITY_ORDER},
            "tests": len(self.tests),
            "tests_linked": len(self.tests) - len(self.unlinked_tests),
        }

    def to_json(self) -> dict:
        return {
            "schema": "groundcase/trace/v1",
            "case_dir": self.case_dir, "system": self.system, "system_root": self.system_root,
            "head": self.head, "dirty_paths": self.dirty_paths,
            "requirements_fingerprint": self.requirements_fingerprint,
            "evidence_used": self.evidence_used,
            "summary": self.summary(),
            "items": [{**asdict(i), "source": str(i.source)} for i in self.items],
            "statuses": [asdict(s) for s in self.statuses],
            "gaps": [asdict(g) for g in self.gaps],
            "unlinked_tests": self.unlinked_tests,
        }


def _strip_symbol(p: str) -> str:
    return p.split("::", 1)[0].strip()


def _touches(changed: list[str], paths: list[str]) -> list[str]:
    """Changed files that are, or sit under, any of ``paths``."""
    out = []
    for c in changed:
        for p in paths:
            p = p.rstrip("/")
            if c == p or c.startswith(p + "/"):
                out.append(c)
                break
    return out


class _Freshness:
    """Answers "has anything relevant changed since this evidence was produced?"."""

    def __init__(self, case: Case):
        self.case = case
        self.root = case.system_root
        self.is_repo = git.is_repo(self.root)
        self._changed: dict[str, list[str] | None] = {}

    def changed_files(self, rec: dict) -> list[str] | None:
        """Files changed since the record's commit; None when that cannot be known."""
        if not self.is_repo:
            return None
        commit = rec["system"].get("commit")
        if not commit:
            return None
        if commit not in self._changed:
            self._changed[commit] = git.changed_since(self.root, commit)
        return self._changed[commit]

    def staleness(self, rec: dict, paths: list[str]) -> str | None:
        """Why the evidence no longer represents ``paths``, or None if it still does."""
        if rec["provenance"] == "imported":
            if not self.is_repo:
                return "imported evidence and the system is not under version control"
            when = datetime.fromisoformat(rec["produced_at"])
            later = git.commits_touching_since(self.root, when, paths)
            dirty = _touches(git.dirty_paths(self.root), paths)
            if later or dirty:
                parts = []
                if later:
                    parts.append(f"{len(later)} commit(s) changed relevant files after the result "
                                 f"file was written (latest: {later[0]})")
                if dirty:
                    parts.append("uncommitted changes in " + ", ".join(dirty[:4]))
                return "; ".join(parts)
            return None
        changed = self.changed_files(rec)
        if changed is None:
            if git.is_shallow(self.root):
                return ("the commit it ran on is not in this shallow clone; fetch the full "
                        "history (in GitHub Actions: actions/checkout with fetch-depth: 0)")
            return "the commit it ran on is unknown"
        # A file that was uncommitted when the evidence ran is unchanged since if its
        # content still hashes the same.
        at_run = rec["system"].get("dirty_sha256", {})
        hit = [f for f in _touches(changed, paths)
               if not (f in at_run and at_run[f] == evidence.file_sha256(self.root / f))]
        if hit:
            more = f" (+{len(hit) - 4} more)" if len(hit) > 4 else ""
            return "changed since it ran: " + ", ".join(hit[:4]) + more
        return None


def build(case: Case) -> Trace:
    cache = case.dir / ".groundcase-cache"
    items = strictdoc.load_items(case.requirement_paths, cache)
    by_uid = {i.uid: i for i in items}
    tests = pytest_links.scan(case.system_root, case.tests)
    records = evidence.load_all(case)
    test_rec, camp_recs = evidence.latest(records)
    manual_recs = evidence.latest_manual(records)
    fresh = _Freshness(case)
    gaps: list[Gap] = []

    def gap(code, severity, subject, message, refs=(), safety=False):
        gaps.append(Gap("", code, severity, subject, message, list(refs), safety))

    # Evidence integrity first: tampered evidence is not evidence.
    usable_test = test_rec
    usable_camps = dict(camp_recs)
    usable_manual = dict(manual_recs)
    for rec in ([test_rec] if test_rec else []) + list(camp_recs.values()) + list(manual_recs.values()):
        bad = evidence.verify_integrity(case, rec)
        if bad:
            gap("EVIDENCE_INTEGRITY", "high", rec["id"],
                "raw evidence does not match its record: " + "; ".join(bad), [rec["id"]])
            if rec is test_rec:
                usable_test = None
            elif rec["kind"] == "manual":
                usable_manual.pop((rec["subject"], rec["method"]), None)
            else:
                usable_camps.pop(rec["campaign"], None)

    # Graph edges.
    children: dict[str, list[str]] = defaultdict(list)
    for i in items:
        for p in i.parents + i.mitigates:
            children[p].append(i.uid)

    def safety_related(uid: str) -> bool:
        seen, stack = set(), [uid]
        while stack:
            u = stack.pop()
            if u in seen or u not in by_uid:
                continue
            seen.add(u)
            it = by_uid[u]
            if it.kind == "HAZARD":
                return True
            stack += it.parents + it.mitigates
        return False

    req_tests: dict[str, list[TestLink]] = defaultdict(list)
    for t in tests:
        for uid in t.verifies:
            if uid not in by_uid:
                gap("DANGLING_LINK", "high", t.nodeid,
                    f"test claims to verify {uid}, which does not exist", [f"{t.file}:{t.line}"])
            elif by_uid[uid].kind == "HAZARD":
                gap("WRONG_LINK_TARGET", "medium", t.nodeid,
                    f"test links to hazard {uid}; tests verify requirements, which mitigate hazards",
                    [f"{t.file}:{t.line}"])
            else:
                req_tests[uid].append(t)
    unlinked = [t.nodeid for t in tests if not t.verifies]

    statuses: list[ReqStatus] = []
    used_manual: list[str] = []
    for it in items:
        if it.kind == "HAZARD":
            if not any(it.uid in by_uid[c].mitigates for c in children[it.uid]):
                gap("UNMITIGATED_HAZARD", "high", it.uid,
                    f"no requirement mitigates hazard {it.uid} ({it.severity})", [it.uid], True)
            continue

        safe = safety_related(it.uid)
        hi = "high" if safe else "medium"
        methods: dict[str, str] = {}
        crit_out: list[dict] = []
        linked = req_tests.get(it.uid, [])

        # Structure.
        if it.tier == "Subsystem" and not (it.parents or it.mitigates):
            gap("ORPHAN", "medium", it.uid, "subsystem requirement derives from nothing", [it.uid], safe)
        for p in it.parents:
            if p in by_uid and by_uid[p].kind == "HAZARD":
                gap("WRONG_RELATION", "low", it.uid,
                    f"{p} is a hazard: link it with ROLE: Mitigates, not as a parent", [it.uid], safe)
        for path in it.implemented_in:
            if not (case.system_root / _strip_symbol(path)).exists():
                gap("BROKEN_LINK", "high", it.uid,
                    f"IMPLEMENTED_IN names {path}, which does not exist", [it.uid], safe)
        if it.tier == "Subsystem" and not it.implemented_in:
            gap("NO_IMPLEMENTATION_LINK", "info", it.uid,
                "no IMPLEMENTED_IN: staleness falls back to every source file", [it.uid], safe)

        impl_paths = [_strip_symbol(p) for p in it.implemented_in] or list(case.sources)

        # Test.
        if "Test" in it.methods or linked:
            if "Test" not in it.methods:
                gap("METHOD_UNDECLARED", "low", it.uid,
                    "tests are linked but VERIFICATION does not list Test", [it.uid], safe)
            if not linked:
                methods["Test"] = MISSING
                gap("NO_TEST", hi, it.uid, "VERIFICATION lists Test but no test is linked", [it.uid], safe)
            elif usable_test is None:
                methods["Test"] = NOT_RUN
                gap("NOT_RUN", hi, it.uid, f"{len(linked)} linked test(s) but no test-run evidence; "
                    "run `groundcase verify`", [t.nodeid for t in linked], safe)
            else:
                res = usable_test["results"]
                missing = [t.nodeid for t in linked if t.nodeid not in res]
                failed = [t.nodeid for t in linked if res.get(t.nodeid, {}).get("outcome") == "failed"]
                skipped = [t.nodeid for t in linked if res.get(t.nodeid, {}).get("outcome") == "skipped"]
                if failed:
                    methods["Test"] = FAIL
                    gap("FAILING", "high", it.uid, f"{len(failed)} linked test(s) failed",
                        failed + [usable_test["id"]], safe)
                elif missing or skipped:
                    methods["Test"] = NOT_RUN
                    gap("NOT_RUN", hi, it.uid,
                        f"linked test(s) absent from {usable_test['id']} or skipped",
                        missing + skipped + [usable_test["id"]], safe)
                else:
                    paths = sorted({t.file for t in linked} | set(impl_paths))
                    why = fresh.staleness(usable_test, paths)
                    dirty_run = _touches(usable_test["system"].get("dirty_paths", []), paths)
                    if why:
                        methods["Test"] = WEAK
                        gap("STALE_EVIDENCE", hi, it.uid, f"tests passed in {usable_test['id']}, "
                            f"but {why}", [usable_test["id"]], safe)
                    elif dirty_run:
                        methods["Test"] = WEAK
                        gap("UNCOMMITTED_EVIDENCE", "medium", it.uid,
                            f"tests passed on uncommitted changes ({', '.join(dirty_run[:3])}); "
                            "the result is not reproducible from any commit", [usable_test["id"]], safe)
                    else:
                        methods["Test"] = PASS

        # Simulation.
        if "Simulation" in it.methods or it.acceptance:
            if "Simulation" not in it.methods:
                gap("METHOD_UNDECLARED", "low", it.uid,
                    "ACCEPTANCE criteria are given but VERIFICATION does not list Simulation",
                    [it.uid], safe)
            if not it.acceptance:
                methods["Simulation"] = MISSING
                gap("NO_ACCEPTANCE_CRITERIA", hi, it.uid,
                    "VERIFICATION lists Simulation but there is no measurable ACCEPTANCE criterion",
                    [it.uid], safe)
            else:
                states = []
                for text in it.acceptance:
                    try:
                        c = criteria.parse(text)
                        if c.campaign not in case.campaigns:
                            raise criteria.CriterionError(f"campaign {c.campaign!r} is not configured")
                    except criteria.CriterionError as e:
                        gap("BAD_CRITERION", "high", it.uid, str(e), [it.uid], safe)
                        crit_out.append({"text": text, "passed": None, "detail": str(e)})
                        states.append(MISSING)
                        continue
                    rec = usable_camps.get(c.campaign)
                    if rec is None:
                        gap("NOT_RUN", hi, it.uid, f"no evidence from campaign {c.campaign!r} for "
                            f"'{c.text}'; run `groundcase campaign run {c.campaign}`", [it.uid], safe)
                        crit_out.append({"text": text, "passed": None, "detail": "not run"})
                        states.append(NOT_RUN)
                        continue
                    try:
                        o = criteria.evaluate(c, rec["results"])
                    except criteria.CriterionError as e:
                        gap("BAD_CRITERION", "high", it.uid, str(e), [it.uid, rec["id"]], safe)
                        crit_out.append({"text": text, "passed": None, "detail": str(e)})
                        states.append(MISSING)
                        continue
                    crit_out.append({"text": text, "passed": o.passed, "detail": o.detail,
                                     "evidence": rec["id"]})
                    if not o.passed:
                        gap("FAILING", "high", it.uid, f"'{c.text}': {o.detail}", [rec["id"]], safe)
                        states.append(FAIL)
                        continue
                    state = PASS
                    if rec["provenance"] == "imported":
                        gap("UNTRUSTED_PROVENANCE", "medium", it.uid,
                            f"'{c.text}' passes only on imported evidence {rec['id']}, whose producing "
                            "commit is unknown; re-run the campaign under Groundcase", [rec["id"]], safe)
                        state = WEAK
                    why = fresh.staleness(rec, list(case.sources))
                    if why:
                        gap("STALE_EVIDENCE", hi, it.uid, f"'{c.text}' passed in {rec['id']}, but {why}",
                            [rec["id"]], safe)
                        state = WEAK
                    states.append(state)
                order = [FAIL, MISSING, NOT_RUN, WEAK, PASS]
                methods["Simulation"] = min(states, key=order.index)

        # Analysis and inspection: a human-reviewed record, or a reminder that one is owed.
        for m in evidence.MANUAL_METHODS:
            rec = usable_manual.get((it.uid, m))
            if m not in it.methods:
                if rec:
                    gap("METHOD_UNDECLARED", "low", it.uid,
                        f"{rec['id']} records an {m.lower()} but VERIFICATION does not list {m}",
                        [rec["id"]], safe)
                continue
            if rec is None:
                methods[m] = MANUAL
                gap("MANUAL_EVIDENCE_REQUIRED", "info", it.uid,
                    f"{m} cannot be checked automatically; record a human-reviewed {m.lower()} "
                    f"with `groundcase record {it.uid} --method {m} --file <report>`", [it.uid], safe)
                continue
            used_manual.append(rec["id"])
            who = rec["recorded_by"]["name"]
            if rec["results"]["outcome"] == "fail":
                methods[m] = FAIL
                gap("FAILING", "high", it.uid, f"the {m.lower()} recorded by {who} in {rec['id']} "
                    f"found the requirement not met: {rec['summary']}", [rec["id"]], safe)
                continue
            why = fresh.staleness(rec, impl_paths)
            if rec["subject_sha256"] != evidence.statement_sha256(it.statement):
                why = "the requirement's statement changed since" + (f"; {why}" if why else "")
            dirty_run = _touches(rec["system"].get("dirty_paths", []), impl_paths)
            if why:
                methods[m] = WEAK
                gap("STALE_EVIDENCE", hi, it.uid, f"the {m.lower()} recorded by {who} in "
                    f"{rec['id']} passed, but {why}", [rec["id"]], safe)
            elif dirty_run:
                methods[m] = WEAK
                gap("UNCOMMITTED_EVIDENCE", "medium", it.uid,
                    f"the {m.lower()} in {rec['id']} reviewed uncommitted changes "
                    f"({', '.join(dirty_run[:3])}); it does not describe any commit", [rec["id"]], safe)
            else:
                methods[m] = PASS

        # An unrecorded analysis or inspection is a reminder (info), not a verdict: the
        # status comes from every method that has evidence or is missing it.
        judged = {m: s for m, s in methods.items() if s != MANUAL}
        if FAIL in judged.values():
            status = "failing"
        elif not judged:
            status = "manual"
        elif all(s == PASS for s in judged.values()):
            status = "verified"
        elif all(s in (PASS, WEAK) for s in judged.values()):
            status = "weak"
        elif any(s in (PASS, WEAK) for s in judged.values()):
            status = "partial"
        else:
            status = "unverified"
        statuses.append(ReqStatus(it.uid, it.title, it.tier, safe, status, methods,
                                  [t.nodeid for t in linked], crit_out))

    # Deterministic gap IDs and order.
    gaps.sort(key=lambda g: (SEVERITY_ORDER[g.severity], g.code, g.subject))
    seen: dict[str, int] = defaultdict(int)
    for g in gaps:
        base = f"{g.code}:{g.subject}"
        seen[base] += 1
        g.id = base if seen[base] == 1 else f"{base}#{seen[base]}"

    root = case.system_root
    return Trace(
        case_dir=str(case.dir), system=case.system_name, system_root=str(root),
        citation_roots=[str(r) for r in case.citation_roots],
        head=git.head(root) if fresh.is_repo else None,
        dirty_paths=git.dirty_paths(root) if fresh.is_repo else [],
        requirements_fingerprint=strictdoc.fingerprint(case.requirement_paths),
        evidence_used=[r["id"] for r in ([usable_test] if usable_test else []) + list(usable_camps.values())]
        + sorted(set(used_manual)),
        items=items, tests=tests, statuses=statuses, gaps=gaps, unlinked_tests=unlinked,
    )


def item_by_uid(trace: Trace) -> dict[str, Item]:
    return {i.uid: i for i in trace.items}


def _norm(text: str) -> str:
    return " ".join(text.split())


def resolve_file_ref(trace: Trace, ref: str, quote: str | None = None) -> str | None:
    """Check a ``path[:line[-line]]`` citation. Returns an error message, or None if valid.

    With ``quote``, the quoted text (whitespace-insensitive) must appear within the cited
    lines, or anywhere in the file when no lines are given. Line numbers drift as code
    changes; a quote makes a stale citation fail instead of silently pointing elsewhere.
    """
    path, _, lines = ref.partition(":")
    bases = [Path(trace.system_root), Path(trace.case_dir), *map(Path, trace.citation_roots)]
    for base in bases:
        f = base / path
        if f.is_file():
            break
    else:
        where = "the system root, the case folder" + (" or the extra citation roots" if trace.citation_roots else "")
        return f"file {path!r} not found in {where}"
    text = f.read_text(errors="replace").splitlines()
    n = len(text)
    lo, hi = 1, n
    if lines:
        try:
            a, _, b = lines.partition("-")
            lo, hi = int(a), int(b or a)
        except ValueError:
            return f"bad line range {lines!r}"
        if not (1 <= lo <= hi <= n):
            return f"{path} has {n} lines; {lines} is out of range"
    if quote:
        q = _norm(quote)
        if not q:
            return "empty quote"
        if q not in _norm(" ".join(text[lo - 1:hi])):
            # Point at the line that holds the text; fall back to the first window of
            # the cited size only for quotes that span several lines.
            found = [i + 1 for i in range(n) if q in _norm(text[i])]
            if not found:
                w = max(hi - lo + 1, 2)
                found = [i + 1 for i in range(n) if q in _norm(" ".join(text[i:i + w]))][:1]
            hint = (f"; it appears at line {found[0]}" + (f" (and {len(found) - 1} more)" if len(found) > 1 else "")
                    if found else "; it does not appear anywhere in the file")
            return f"quote {quote!r} not found at {ref}{hint}"
    return None
