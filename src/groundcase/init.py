"""``groundcase init``: create a new case for a system.

Writes groundcase.toml, the StrictDoc grammar, an example requirements document and a
.gitignore into a new folder. The example document is valid and traceable as it is, so
``groundcase trace`` works straight away; replace it with your own requirements.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .adapters.strictdoc import GRAMMAR_FILE
from .config import CONFIG_NAME

TOML = """\
# Groundcase case for {name}.
# Paths are relative to this folder.

[system]
name = "{name}"
root = "{root}"            # the repository being assessed
sources = ["src"]          # source folders: changes here make simulation evidence stale
tests = ["tests"]          # where tests carry @pytest.mark.verifies("REQ-ID") markers

[requirements]
paths = ["requirements"]   # StrictDoc .sdoc files

[verify]
# Run from the system root; Groundcase adds --junitxml itself.
command = "{test_command}"
timeout_minutes = 30

# A campaign runs a simulation or evaluation that writes a JSON result shaped
# {{row: {{metric: value}}}}. {{out}} is the folder Groundcase gives it.
# Requirements check it with ACCEPTANCE lines: <campaign> / <row glob> / <metric> <op> <number>
#
# [campaigns.sim]
# command = "python -m mysim --out {{out}}"
# output = "results.json"
# estimate_minutes = 5

# Let findings cite files outside the system and this folder (e.g. a domain pack):
# [citations]
# extra_roots = ["../shared"]
"""

EXAMPLE = """\
[DOCUMENT]
TITLE: Example requirements (replace me)

[GRAMMAR]
IMPORT_FROM_FILE: groundcase.sgra

[TEXT]
STATEMENT: >>>
An example to start from: one hazard and one requirement that mitigates it.
Replace this file with your own requirements; keep the GRAMMAR line.
<<<

[HAZARD]
UID: EX-HAZ-1
TITLE: Example hazard
STATEMENT: >>>
Something the system could do that leads to harm.
<<<
SEVERITY: Major

[REQUIREMENT]
UID: EX-REQ-1
TIER: System
VERIFICATION: Test
TITLE: Example requirement
STATEMENT: >>>
The system shall do something measurable that prevents EX-HAZ-1.
<<<
RELATIONS:
- TYPE: Parent
  VALUE: EX-HAZ-1
  ROLE: Mitigates
"""


def create(case_dir: Path, system: Path, name: str | None = None,
           test_command: str = "python -m pytest -q") -> list[Path]:
    case_dir = case_dir.resolve()
    system = system.resolve()
    if (case_dir / CONFIG_NAME).exists():
        raise FileExistsError(f"{case_dir / CONFIG_NAME} already exists")
    if not system.is_dir():
        raise FileNotFoundError(f"system folder {system} does not exist")
    req = case_dir / "requirements"
    req.mkdir(parents=True, exist_ok=True)
    root = Path(os.path.relpath(system, case_dir)).as_posix()
    files = {
        case_dir / CONFIG_NAME: TOML.format(name=name or system.name, root=root,
                                            test_command=test_command),
        req / "example.sdoc": EXAMPLE,
        case_dir / ".gitignore": ".groundcase-cache/\n",
    }
    written = []
    for path, text in files.items():
        if not path.exists():
            path.write_text(text)
            written.append(path)
    shutil.copy(GRAMMAR_FILE, req / GRAMMAR_FILE.name)
    written.append(req / GRAMMAR_FILE.name)
    return written
