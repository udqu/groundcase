"""The format-neutral model that every adapter produces and the trace engine consumes."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

METHODS = ("Test", "Simulation", "Analysis", "Inspection")


@dataclass
class Item:
    """An authored artefact with an ID: a requirement or a hazard."""
    uid: str
    kind: str                                   # "REQUIREMENT" | "HAZARD"
    title: str
    statement: str
    source: Path                                # the file it was authored in
    line: int | None = None                     # line of its UID in that file
    tier: str | None = None                     # System | Subsystem (requirements)
    severity: str | None = None                 # hazards
    methods: list[str] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    implemented_in: list[str] = field(default_factory=list)
    parents: list[str] = field(default_factory=list)     # derived from
    mitigates: list[str] = field(default_factory=list)   # hazards it mitigates
    rationale: str | None = None

    @property
    def ref(self) -> str:
        return f"{self.source.name}:{self.line}" if self.line else self.source.name


@dataclass
class TestLink:
    """A test function and the requirement IDs it claims to verify."""
    nodeid: str                                 # tests/test_x.py::test_y (no params)
    file: str                                   # repo-relative
    line: int
    verifies: list[str]
