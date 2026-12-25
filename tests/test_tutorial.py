"""Keep the tutorial complete and true.

1. Coverage: every gap code the engine can emit, every status and every CLI command must
   appear in the tutorial or the glossary, so new features can't silently go undocumented.
2. End to end: the tutorial's main story, replayed on a fresh copy of stopbot, must produce
   the outcomes the tutorial describes.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import commit_all, git
from groundcase import evidence
from groundcase.cli import parser
from groundcase.config import load_case
from groundcase.init import create
from groundcase.trace import build

REPO = Path(__file__).resolve().parents[1]
TUTORIAL = REPO / "examples" / "tutorial"
DOCS = (TUTORIAL / "TUTORIAL.md").read_text() + (TUTORIAL / "GLOSSARY.md").read_text()


def _gap_codes() -> set[str]:
    src = (REPO / "src" / "groundcase" / "trace.py").read_text()
    return set(re.findall(r'gap\(\s*"([A-Z_]+)"', src))


def _commands() -> set[str]:
    sub = next(a for a in parser()._actions if a.__class__.__name__ == "_SubParsersAction")
    return set(sub.choices)


def test_the_gap_code_list_is_found():
    assert len(_gap_codes()) >= 18          # guards the regex above against silently matching nothing


@pytest.mark.parametrize("code", sorted(_gap_codes()))
def test_every_gap_code_is_documented(code):
    assert f"`{code}`" in DOCS


@pytest.mark.parametrize("status", ["verified", "weak", "partial", "failing", "unverified", "manual"])
def test_every_status_is_documented(status):
    assert f"**{status}**" in DOCS


@pytest.mark.parametrize("cmd", sorted(_commands()))
def test_every_command_is_documented(cmd):
    assert f"groundcase {cmd}" in DOCS


@pytest.mark.parametrize("concept", ["quote", "extra_roots", "--fail-on", "Mitigates", "IMPLEMENTED_IN",
                                     "ACCEPTANCE", "RATIONALE", "pytestmark", "Domain pack",
                                     "fingerprint", "Imported evidence", "Guardrail"])
def test_key_concepts_are_documented(concept):
    assert concept in DOCS


# --- the main story, end to end ---------------------------------------------------
def _codes(tr):
    return {g.id.split("#")[0] for g in tr.gaps}


def test_the_tutorial_main_story_produces_what_the_tutorial_says(tmp_path):
    work = tmp_path / "gc-tutorial"
    shutil.copytree(TUTORIAL, work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    sb = work / "stopbot"
    git(sb, "init", "-q")
    commit_all(sb, "stopbot as delivered")

    # ch. 2: create the case
    create(work / "case", sb)
    toml = work / "case" / "groundcase.toml"
    py = sys.executable
    text = toml.read_text().replace('sources = ["src"]', 'sources = ["stopbot"]')
    text = text.replace('command = "python -m pytest -q"', f'command = "{py} -m pytest -q -p no:cacheprovider"')
    text += f'\n[campaigns.stopbot]\ncommand = "{py} -m stopbot.campaign --out {{out}}"\noutput = "campaign.json"\n'
    toml.write_text(text)
    (work / "case" / "requirements" / "example.sdoc").unlink()
    shutil.copy(TUTORIAL / "case-files" / "stopbot.sdoc", work / "case" / "requirements")
    case = load_case(work / "case")

    # ch. 3: the first trace
    tr = build(case)
    assert {"NOT_RUN:SR-1", "NO_TEST:SR-3", "UNMITIGATED_HAZARD:HZ-3",
            "MANUAL_EVIDENCE_REQUIRED:SR-5"} <= _codes(tr)

    # ch. 4: link a test
    tests = sb / "tests" / "test_controller.py"
    tests.write_text(tests.read_text() + '''

@pytest.mark.verifies("SR-3")
def test_the_braking_command_never_exceeds_the_payload_limit():
    for floor in ("dry", "wet"):
        for speed in (0.5, 1.0, 1.5):
            r = run(Scenario(speed=speed, floor=floor), seed=1)
            assert r.max_decel_cmd <= 3.0
''')
    commit_all(sb, "Test the braking limit (SR-3)")
    assert "NO_TEST:SR-3" not in _codes(build(case))

    # ch. 5: evidence; partial after tests only, then the wet-floor failure
    evidence.run_tests(case)
    st = {s.uid: s.status for s in build(case).statuses}
    assert st["SR-1"] == "partial" and st["SR-3"] == "verified"
    evidence.run_campaign(case, "stopbot")
    tr = build(case)
    fail = next(g for g in tr.gaps if g.id == "FAILING:SR-1")
    assert "wet-1.5" in fail.message

    # ch. 6: fix, stale, re-run, green
    ctl = sb / "stopbot" / "controller.py"
    ctl.write_text(re.sub(r"^ASSUMED_DECEL = 3\.0 .*$",
                          "ASSUMED_DECEL = 1.4       # m/s^2, worst floor we operate on (wet: 0.15 g)",
                          ctl.read_text(), flags=re.M))
    tr = build(case)
    assert "STALE_EVIDENCE:SR-1" in _codes(tr)
    assert {s.uid: s.status for s in tr.statuses}["SR-3"] == "weak"
    commit_all(sb, "Assume the worst floor")
    evidence.run_tests(case)
    evidence.run_campaign(case, "stopbot")
    tr = build(case)
    assert not any(g.code in ("FAILING", "STALE_EVIDENCE") for g in tr.gaps)

    # ch. 7: SR-4 mitigates HZ-3, checked against existing evidence
    sdoc = case.requirement_paths[0] / "stopbot.sdoc"
    sr4 = re.search(r"\[REQUIREMENT\]\nUID: SR-4\n.*?ROLE: Mitigates\n",
                    (TUTORIAL / "TUTORIAL.md").read_text(), flags=re.S).group(0)
    sdoc.write_text(sdoc.read_text().replace("[REQUIREMENT]\nUID: SR-5", sr4 + "\n[REQUIREMENT]\nUID: SR-5", 1))
    tr = build(case)
    assert {s.uid: s.status for s in tr.statuses}["SR-4"] == "verified"
    assert {g.code for g in tr.gaps} == {"MANUAL_EVIDENCE_REQUIRED"}

    # ch. 10: inspect SR-5: it fails, the tutorial's fix, then it passes and nothing is left
    sr5 = next(i for i in tr.items if i.uid == "SR-5")
    report = work / "case" / "inspection-sr5.md"
    report.write_text("CRUISE_SPEED is defined but never used.\n")
    evidence.record_manual(case, "SR-5", sr5.statement, "Inspection", "fail", [report],
                           "nothing limits speed", "Reader", "safety engineer")
    tr = build(case)
    assert {s.uid: s.status for s in tr.statuses}["SR-5"] == "failing"
    assert "FAILING:SR-5" in _codes(tr)
    added = re.findall(r"^(.*?)\s*(?:# ←|← add)", (TUTORIAL / "TUTORIAL.md").read_text(), flags=re.M)
    assert len(added) == 2, added
    fix = "\n".join(added) + "\n"           # the two lines the tutorial marks "← add"
    anchor = "            return Command(BRAKE_DECEL if speed > 0 else 0.0, True, True)\n"
    assert anchor in ctl.read_text()
    ctl.write_text(ctl.read_text().replace(anchor, anchor + fix, 1))
    commit_all(sb, "Enforce the speed limit (SR-5)")
    assert "STALE_EVIDENCE:SR-1" in _codes(build(case))
    evidence.run_tests(case)
    evidence.run_campaign(case, "stopbot")
    report.write_text("Above CRUISE_SPEED the controller brakes.\n")
    evidence.record_manual(case, "SR-5", sr5.statement, "Inspection", "pass", [report],
                           "the controller brakes above the limit", "Reader", "safety engineer")
    tr = build(case)
    assert all(s.status == "verified" for s in tr.statuses)
    assert tr.gaps == []


def test_the_main_story_holds_on_a_machine_fast_enough_to_make_every_record_in_one_second(
        tmp_path, monkeypatch):
    # Evidence IDs have one-second resolution; a fast CI runner once made two campaign
    # records in the same second, and the older one was taken as the newest.
    from datetime import datetime, timezone
    frozen = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(evidence, "_now", lambda: frozen)
    test_the_tutorial_main_story_produces_what_the_tutorial_says(tmp_path)
    ids = [p.stem for p in (tmp_path / "gc-tutorial" / "case" / "evidence").glob("EV-*.json")]
    assert any(i.endswith("-2") for i in ids)            # the clash really happened
