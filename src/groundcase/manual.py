"""Recording a human-reviewed analysis or inspection, from an interactive terminal only."""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

from . import evidence
from .adapters import strictdoc
from .config import Case


def record(case: Case, uid: str, method: str | None, files: list[Path]) -> Path:
    """Ask the reviewer for the outcome and a summary, then write the evidence record.

    Refuses to run without an interactive terminal: an analysis or inspection counts as
    evidence because a named person reviewed it, which an agent or a script cannot claim.
    """
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise PermissionError("analyses and inspections are recorded only from an interactive "
                              "terminal, by the person who did them; agents and scripts cannot "
                              "record them")
    items = {i.uid: i for i in strictdoc.load_items(case.requirement_paths,
                                                    case.dir / ".groundcase-cache")}
    it = items.get(uid)
    if it is None or it.kind != "REQUIREMENT":
        raise ValueError(f"{uid} is not a requirement in this case")
    declared = [m for m in evidence.MANUAL_METHODS if m in it.methods]
    if method is None:
        if len(declared) != 1:
            raise ValueError(f"{uid} declares {' and '.join(declared) or 'neither Analysis nor Inspection'}; "
                             "choose one with --method")
        method = declared[0]
    if method not in declared:
        raise ValueError(f"{uid}'s VERIFICATION does not list {method}; add it to the requirement first")

    print(f"{uid}: {it.title}\n\n  {' '.join(it.statement.split())}\n\n"
          f"Recording an {method.lower()} with: {', '.join(str(f) for f in files)}\n")
    name = input("Your name: ").strip()
    role = input("Your role (e.g. safety engineer, test engineer): ").strip()
    outcome = ""
    while outcome not in evidence.OUTCOMES:
        outcome = input("Outcome: is the requirement met? [pass/fail]: ").strip()
    summary = ""
    while not summary:
        summary = input("Summary (required: what you checked and what you found): ").strip()
    return evidence.record_manual(case, uid, it.statement, method, outcome, files, summary,
                                  name, role, getpass.getuser())
