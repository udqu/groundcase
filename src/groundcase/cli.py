"""The ``groundcase`` command."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import NAME, __version__, assess, evidence
from .adapters.strictdoc import GRAMMAR_FILE, StrictDocError
from .config import ConfigError, load_case
from .findings import validate as validate_findings
from .report import markdown
from .trace import SEVERITY_ORDER, build


def _trace(a):
    case = load_case(a.case)
    return case, build(case)


def cmd_trace(a) -> int:
    case, tr = _trace(a)
    if a.json:
        text = json.dumps(tr.to_json(), indent=2)
    else:
        text = markdown(tr, None if a.all else 40)
    if a.out:
        Path(a.out).write_text(text + ("\n" if a.json else ""))
        print(f"wrote {a.out}")
    else:
        print(text)
    if a.fail_on:
        limit = SEVERITY_ORDER[a.fail_on]
        if any(SEVERITY_ORDER[g.severity] <= limit for g in tr.gaps):
            return 1
    return 0


def cmd_show(a) -> int:
    case, tr = _trace(a)
    items = {i.uid: i for i in tr.items}
    it = items.get(a.uid)
    if it is None:
        print(f"no item {a.uid}", file=sys.stderr)
        return 2
    st = next((s for s in tr.statuses if s.uid == a.uid), None)
    tests = [t for t in tr.tests if a.uid in t.verifies]
    children = [i.uid for i in tr.items if a.uid in i.parents + i.mitigates]
    out = {
        "uid": it.uid, "kind": it.kind, "title": it.title, "tier": it.tier,
        "severity": it.severity, "statement": it.statement, "rationale": it.rationale,
        "source": f"{it.source}:{it.line}", "methods": it.methods, "acceptance": it.acceptance,
        "implemented_in": it.implemented_in, "parents": it.parents, "mitigates": it.mitigates,
        "children": children,
        "tests": [{"nodeid": t.nodeid, "at": f"{t.file}:{t.line}"} for t in tests],
        "status": st.status if st else None, "method_states": st.methods if st else None,
        "criteria": st.criteria if st else None,
        "gaps": [{"id": g.id, "severity": g.severity, "message": g.message}
                 for g in tr.gaps if g.subject == a.uid],
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_items(a) -> int:
    case, tr = _trace(a)
    if a.json:
        print(json.dumps([{"uid": i.uid, "kind": i.kind, "tier": i.tier, "title": i.title,
                           "statement": i.statement, "source": f"{i.source}:{i.line}"}
                          for i in tr.items], indent=2))
    else:
        for i in tr.items:
            print(f"{i.uid:10} {i.kind:11} {i.tier or i.severity or '':11} {i.title}")
    return 0


def cmd_verify(a) -> int:
    case = load_case(a.case)
    print(f"running tests of {case.system_name} in {case.system_root} ...", flush=True)
    p = evidence.run_tests(case, a.pytest_args)
    rec = json.loads(p.read_text())
    res = rec["results"]
    n_fail = sum(r["outcome"] == "failed" for r in res.values())
    print(f"recorded {rec['id']}: {len(res)} tests, {n_fail} failed, exit {rec['exit_code']}, "
          f"{rec['duration_s']} s, commit {(rec['system']['commit'] or 'n/a')[:10]}"
          + (f", {len(rec['system']['dirty_paths'])} uncommitted file(s)"
             if rec["system"]["dirty_paths"] else ""))
    return 0


def cmd_campaign(a) -> int:
    case = load_case(a.case)
    if a.action == "list":
        for c in case.campaigns.values():
            est = f" (~{c.estimate_minutes:g} min)" if c.estimate_minutes else ""
            print(f"{c.name}{est}: {c.command}")
        return 0
    if a.action == "run":
        c = case.campaigns.get(a.name)
        est = f", ~{c.estimate_minutes:g} min" if c and c.estimate_minutes else ""
        print(f"running campaign {a.name}{est} ...", flush=True)
        p = evidence.run_campaign(case, a.name)
    else:
        if not a.file:
            print("campaign import needs a result FILE", file=sys.stderr)
            return 2
        p = evidence.import_campaign(case, a.name, Path(a.file), a.note)
    print(f"recorded {p.stem}")
    return 0


def cmd_findings(a) -> int:
    case, tr = _trace(a)
    ev = {r["id"] for r in evidence.load_all(case)}
    doc = json.loads(Path(a.file).read_text())
    errs = validate_findings(doc, tr, ev)
    if errs:
        print(f"REJECTED: {len(errs)} problem(s)")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(doc['findings'])} finding(s), every citation resolves")
    return 0


def cmd_assess(a) -> int:
    case, tr = _trace(a)
    p = assess.create(case, tr, [Path(f) for f in a.findings], a.title, a.assume)
    print(f"wrote {p} and {p.with_suffix('.md')}")
    return 0


def cmd_decide(a) -> int:
    case = load_case(a.case)
    p = assess.decide(case, a.assessment)
    print(f"recorded {p}")
    return 0


def cmd_record(a) -> int:
    from .manual import record
    case = load_case(a.case)
    p = record(case, a.uid, a.method, [Path(f) for f in a.file])
    print(f"recorded {p.stem}")
    return 0


def cmd_check(a) -> int:
    case = load_case(a.case)
    problems = assess.check(case)
    for pr in problems:
        print(f"  - {pr}")
    print("integrity OK" if not problems else f"{len(problems)} integrity problem(s)")
    return 1 if problems else 0


def cmd_safety_case(a) -> int:
    from .safetycase import markdown as sc_markdown
    case, tr = _trace(a)
    text = sc_markdown(tr)
    if a.out:
        Path(a.out).write_text(text)
        print(f"wrote {a.out}")
    else:
        print(text)
    return 0


def cmd_init(a) -> int:
    from .init import create
    written = create(Path(a.dir), Path(a.system), a.name, a.test_command)
    for w in written:
        print(f"wrote {w}")
    print(f"\nnext: cd {a.dir} && groundcase trace")
    return 0


def cmd_grammar(a) -> int:
    dest = Path(a.dir) / GRAMMAR_FILE.name
    shutil.copy(GRAMMAR_FILE, dest)
    print(f"wrote {dest}; in each .sdoc use:\n\n[GRAMMAR]\nIMPORT_FROM_FILE: {GRAMMAR_FILE.name}")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=NAME, description="Requirements-to-evidence traceability.")
    p.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    p.add_argument("--case", type=Path, default=None,
                   help="case folder (default: nearest parent with groundcase.toml)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create a new case for a system")
    s.add_argument("dir", help="the new case folder")
    s.add_argument("--system", required=True, help="path to the system's repository")
    s.add_argument("--name", help="system name (default: the system folder's name)")
    s.add_argument("--test-command", default="python -m pytest -q",
                   help="command that runs the system's tests (default: %(default)s)")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("trace", help="build the trace graph and report gaps")
    s.add_argument("--json", action="store_true")
    s.add_argument("--all", action="store_true", help="list every gap")
    s.add_argument("--out")
    s.add_argument("--fail-on", choices=list(SEVERITY_ORDER),
                   help="exit 1 if any gap is at least this severe (for CI)")
    s.set_defaults(fn=cmd_trace)

    s = sub.add_parser("show", help="one requirement or hazard with its links, evidence and gaps")
    s.add_argument("uid")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("items", help="list requirements and hazards")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_items)

    s = sub.add_parser("verify", help="run the system's tests and record evidence")
    s.add_argument("pytest_args", nargs=argparse.REMAINDER,
                   help="extra arguments for the test command (after --)")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("campaign", help="run, import or list simulation campaigns")
    s.add_argument("action", choices=["run", "import", "list"])
    s.add_argument("name", nargs="?")
    s.add_argument("file", nargs="?")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_campaign)

    s = sub.add_parser("findings", help="validate a findings file written by a skill")
    s.add_argument("action", choices=["validate"])
    s.add_argument("file")
    s.set_defaults(fn=cmd_findings)

    s = sub.add_parser("assess", help="freeze a reproducible assessment")
    s.add_argument("--findings", nargs="*", default=[])
    s.add_argument("--title")
    s.add_argument("--assume", action="append", default=[], help="an assumption (repeatable)")
    s.set_defaults(fn=cmd_assess)

    s = sub.add_parser("decide", help="record a human decision (interactive only)")
    s.add_argument("assessment")
    s.set_defaults(fn=cmd_decide)

    s = sub.add_parser("record", help="record a human-reviewed analysis or inspection (interactive only)")
    s.add_argument("uid", help="the requirement analysed or inspected")
    s.add_argument("--method", choices=["Analysis", "Inspection"],
                   help="needed only when the requirement declares both")
    s.add_argument("--file", action="append", required=True,
                   help="the report, checklist or analysis (repeatable)")
    s.set_defaults(fn=cmd_record)

    s = sub.add_parser("check", help="verify integrity of evidence, assessments, decisions")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("safety-case", help="render hazards -> requirements -> evidence as a diagram")
    s.add_argument("--out", help="write Markdown (with a Mermaid diagram) to this file")
    s.set_defaults(fn=cmd_safety_case)

    s = sub.add_parser("grammar", help="copy the Groundcase StrictDoc grammar into a folder")
    s.add_argument("dir")
    s.set_defaults(fn=cmd_grammar)
    return p


def main(argv=None) -> None:
    a = parser().parse_args(argv)
    if a.cmd == "campaign" and a.action != "list" and not a.name:
        parser().error("campaign run/import needs a NAME")
    if getattr(a, "pytest_args", None) and a.pytest_args[0] == "--":
        a.pytest_args = a.pytest_args[1:]
    try:
        sys.exit(a.fn(a))
    except (ConfigError, StrictDocError, ValueError, FileNotFoundError, FileExistsError,
            PermissionError, RuntimeError) as e:
        print(f"{NAME}: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
