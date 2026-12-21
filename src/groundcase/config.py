"""A *case* is one system under assessment.

It is a folder holding groundcase.toml, the authored requirements, and the generated
evidence, assessments and decisions.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = "groundcase.toml"


class ConfigError(Exception):
    pass


@dataclass
class Campaign:
    name: str
    command: str          # may contain {out}: the folder the campaign writes into
    output: str           # result file, relative to {out}
    estimate_minutes: float | None = None


@dataclass
class Case:
    dir: Path                                  # the case folder
    system_name: str
    system_root: Path                          # the repository being assessed
    sources: list[str]
    tests: list[str]
    requirement_paths: list[Path]
    verify_command: str | None
    verify_timeout_min: float
    campaigns: dict[str, Campaign] = field(default_factory=dict)
    domain: str | None = None
    citation_roots: list[Path] = field(default_factory=list)   # extra folders findings may cite

    @property
    def evidence_dir(self) -> Path:
        return self.dir / "evidence"

    @property
    def assessments_dir(self) -> Path:
        return self.dir / "assessments"

    @property
    def decisions_dir(self) -> Path:
        return self.dir / "decisions"


def find_case(start: Path | None = None) -> Path:
    """Walk up from ``start`` to the nearest folder with a groundcase.toml."""
    p = (start or Path.cwd()).resolve()
    for d in (p, *p.parents):
        if (d / CONFIG_NAME).is_file():
            return d
    raise ConfigError(f"no {CONFIG_NAME} found in {p} or any parent; pass --case")


def load_case(case_dir: Path | None = None) -> Case:
    d = find_case(case_dir)
    raw = tomllib.loads((d / CONFIG_NAME).read_text())
    try:
        sysc = raw["system"]
        root = (d / sysc["root"]).resolve()
    except KeyError as e:
        raise ConfigError(f"{d / CONFIG_NAME}: missing {e}") from None
    if not root.is_dir():
        raise ConfigError(f"system root {root} does not exist")
    req = raw.get("requirements", {})
    ver = raw.get("verify", {})
    camps = {}
    for n, c in raw.get("campaigns", {}).items():
        try:
            camps[n] = Campaign(n, c["command"], c["output"], c.get("estimate_minutes"))
        except KeyError as e:
            raise ConfigError(f"campaign {n!r}: missing {e}") from None
    return Case(
        dir=d,
        system_name=sysc.get("name", root.name),
        system_root=root,
        sources=sysc.get("sources", ["src"]),
        tests=sysc.get("tests", ["tests"]),
        requirement_paths=[(d / p).resolve() for p in req.get("paths", ["requirements"])],
        verify_command=ver.get("command"),
        verify_timeout_min=float(ver.get("timeout_minutes", 30)),
        campaigns=camps,
        domain=raw.get("domain"),
        citation_roots=[(d / r).resolve() for r in raw.get("citations", {}).get("extra_roots", [])],
    )
