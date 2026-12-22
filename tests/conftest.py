"""A tiny system under assessment, built fresh in a temp folder for each test.

    system/                git repo
      src/brake.py         implements REQ-2
      tests/test_brake.py  verifies REQ-2 (and one dangling link)
    case/
      groundcase.toml
      requirements/*.sdoc  HAZ-1, HAZ-2 (unmitigated), REQ-1..REQ-4
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from groundcase.adapters.strictdoc import GRAMMAR_FILE
from groundcase.config import load_case

REQS = """\
[DOCUMENT]
TITLE: Mini

[GRAMMAR]
IMPORT_FROM_FILE: groundcase.sgra

[HAZARD]
UID: HAZ-1
TITLE: Overrun
STATEMENT: >>>
Vehicle fails to stop.
<<<
SEVERITY: Catastrophic

[HAZARD]
UID: HAZ-2
TITLE: Nobody mitigates me
STATEMENT: >>>
Unmitigated.
<<<
SEVERITY: Major

[REQUIREMENT]
UID: REQ-1
TIER: System
VERIFICATION: Simulation
TITLE: Stopping distance
STATEMENT: >>>
The vehicle shall stop within 10 m.
<<<
ACCEPTANCE: >>>
stop / * / distance <= 10
<<<
RELATIONS:
- TYPE: Parent
  VALUE: HAZ-1
  ROLE: Mitigates

[REQUIREMENT]
UID: REQ-2
TIER: Subsystem
VERIFICATION: Test
TITLE: Brake command
STATEMENT: >>>
The brake shall saturate at 1.0.
<<<
IMPLEMENTED_IN: >>>
src/brake.py
<<<
RELATIONS:
- TYPE: Parent
  VALUE: REQ-1

[REQUIREMENT]
UID: REQ-3
TIER: Subsystem
VERIFICATION: Test
TITLE: Untested and parentless
STATEMENT: >>>
Something.
<<<

[REQUIREMENT]
UID: REQ-4
TIER: System
VERIFICATION: Simulation
TITLE: No criterion
STATEMENT: >>>
The vehicle shall be pleasant.
<<<
"""

SRC = "def brake(x):\n    return min(x, 1.0)\n"

TESTS = """\
import pytest
from brake import brake

@pytest.mark.verifies("REQ-2")
@pytest.mark.parametrize("x", [0.5, 2.0])
def test_brake_saturates(x):
    assert brake(x) <= 1.0

@pytest.mark.verifies("REQ-99")
def test_dangling():
    assert True

def test_unlinked():
    assert True
"""

CAMPAIGN = """\
import json, sys, pathlib
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
d = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
json.dump({"dry": {"distance": d}, "wet": {"distance": d + 1}}, open(out / "stop.json", "w"))
"""


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def commit_all(root: Path, msg: str = "c") -> None:
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", msg)


def mini_case_in(sysroot: Path, case: Path):
    """The mini system and case at given locations, without git setup."""
    (sysroot / "src").mkdir(parents=True)
    (sysroot / "tests").mkdir()
    (sysroot / "src" / "brake.py").write_text(SRC)
    (sysroot / "tests" / "test_brake.py").write_text(TESTS)
    (sysroot / "tests" / "conftest.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'src'))\n")
    (sysroot / "pytest.ini").write_text("[pytest]\nmarkers =\n    verifies(*ids): requirement links\n")
    (case / "requirements").mkdir(parents=True)
    shutil.copy(GRAMMAR_FILE, case / "requirements")
    (case / "requirements" / "mini.sdoc").write_text(REQS)
    import os
    (case / "groundcase.toml").write_text(textwrap.dedent(f"""\
        [system]
        name = "mini"
        root = "{os.path.relpath(sysroot, case)}"
        [verify]
        command = "{sys.executable} -m pytest -q -p no:cacheprovider"
        """))
    return load_case(case)


@pytest.fixture
def mini(tmp_path):
    sysroot = tmp_path / "system"
    (sysroot / "src").mkdir(parents=True)
    (sysroot / "tests").mkdir()
    (sysroot / "src" / "brake.py").write_text(SRC)
    (sysroot / "tests" / "test_brake.py").write_text(TESTS)
    (sysroot / "tests" / "conftest.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'src'))\n")
    (sysroot / "pytest.ini").write_text("[pytest]\nmarkers =\n    verifies(*ids): requirement links\n")
    (sysroot / "sim.py").write_text(CAMPAIGN)
    git(sysroot, "init", "-q")
    commit_all(sysroot, "initial")

    case = tmp_path / "case"
    (case / "requirements").mkdir(parents=True)
    shutil.copy(GRAMMAR_FILE, case / "requirements")
    (case / "requirements" / "mini.sdoc").write_text(REQS)
    py = sys.executable
    (case / "groundcase.toml").write_text(textwrap.dedent(f"""\
        [system]
        name = "mini"
        root = "../system"
        [verify]
        command = "{py} -m pytest -q -p no:cacheprovider"
        [campaigns.stop]
        command = "{py} sim.py {{out}}"
        output = "stop.json"
        [campaigns.stopbad]
        command = "{py} sim.py {{out}} 12"
        output = "stop.json"
        """))
    return load_case(case)


def gap_codes(trace, subject=None):
    return {g.code for g in trace.gaps if subject is None or g.subject == subject}


def status(trace, uid):
    return next(s.status for s in trace.statuses if s.uid == uid)


def write_json(p: Path, doc: dict) -> Path:
    p.write_text(json.dumps(doc))
    return p
