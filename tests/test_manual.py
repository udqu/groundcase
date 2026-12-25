"""Recorded analyses and inspections: human-reviewed evidence with attachments."""
import subprocess
import sys

import pytest

from conftest import commit_all, gap_codes, status
from groundcase import assess, evidence
from groundcase.trace import build

STATEMENT = "The brake shall saturate at 1.0."


def _inspected(case):
    """Make REQ-2 (safety-related, brake saturation) verified by Test and Inspection."""
    sdoc = case.dir / "requirements" / "mini.sdoc"
    text = sdoc.read_text()
    old = "VERIFICATION: Test\nTITLE: Brake command"
    assert old in text
    sdoc.write_text(text.replace(old, "VERIFICATION: Test, Inspection\nTITLE: Brake command"))


def _record(case, tmp_path, outcome="pass", statement=STATEMENT, name="report.md"):
    report = tmp_path / name
    report.write_text("Reviewed src/brake.py: min(x, 1.0) saturates the command.\n")
    return evidence.record_manual(case, "REQ-2", statement, "Inspection", outcome, [report],
                                  "Read the code; the command is clamped at 1.0.", "A. Reviewer",
                                  "safety engineer", "tester")


def _methods(tr, uid):
    return next(s.methods for s in tr.statuses if s.uid == uid)


def test_an_unrecorded_inspection_is_a_reminder_that_says_how_to_record_it(mini):
    _inspected(mini)
    evidence.run_tests(mini)
    tr = build(mini)
    assert _methods(tr, "REQ-2")["Inspection"] == "manual"
    assert status(tr, "REQ-2") == "verified"            # the reminder is not a verdict
    msg = next(g.message for g in tr.gaps if g.code == "MANUAL_EVIDENCE_REQUIRED")
    assert "groundcase record REQ-2 --method Inspection" in msg


def test_a_passing_inspection_closes_the_reminder_and_is_used_as_evidence(mini, tmp_path):
    _inspected(mini)
    evidence.run_tests(mini)
    rec = _record(mini, tmp_path)
    tr = build(mini)
    assert _methods(tr, "REQ-2")["Inspection"] == "pass"
    assert "MANUAL_EVIDENCE_REQUIRED" not in gap_codes(tr, "REQ-2")
    assert status(tr, "REQ-2") == "verified"
    assert rec.stem in tr.evidence_used


def test_a_failed_inspection_fails_the_requirement(mini, tmp_path):
    _inspected(mini)
    evidence.run_tests(mini)
    _record(mini, tmp_path, outcome="fail")
    tr = build(mini)
    assert status(tr, "REQ-2") == "failing"
    failing = next(g for g in tr.gaps if g.code == "FAILING" and g.subject == "REQ-2")
    assert failing.severity == "high" and "A. Reviewer" in failing.message


def test_an_inspection_goes_stale_when_the_code_changes(mini, tmp_path):
    _inspected(mini)
    _record(mini, tmp_path)
    (mini.system_root / "src" / "brake.py").write_text("def brake(x):\n    return min(x, 0.9)\n")
    commit_all(mini.system_root)
    tr = build(mini)
    assert _methods(tr, "REQ-2")["Inspection"] == "weak"
    stale = next(g for g in tr.gaps if g.code == "STALE_EVIDENCE" and g.subject == "REQ-2")
    assert "src/brake.py" in stale.message


def test_an_inspection_goes_stale_when_the_requirement_is_reworded(mini, tmp_path):
    _inspected(mini)
    _record(mini, tmp_path, statement="The brake shall saturate at 2.0.")   # reviewed other wording
    tr = build(mini)
    stale = next(g for g in tr.gaps if g.code == "STALE_EVIDENCE" and g.subject == "REQ-2")
    assert "statement changed" in stale.message


def test_whitespace_changes_in_the_statement_do_not_make_it_stale(mini, tmp_path):
    _inspected(mini)
    _record(mini, tmp_path, statement="  The brake shall\nsaturate at 1.0. ")
    assert "STALE_EVIDENCE" not in gap_codes(build(mini), "REQ-2")


def test_a_tampered_attachment_is_detected_and_the_inspection_not_used(mini, tmp_path):
    _inspected(mini)
    rec = _record(mini, tmp_path)
    attached = mini.evidence_dir / "raw" / rec.stem / "report.md"
    attached.write_text(attached.read_text() + "edited later\n")
    tr = build(mini)
    assert "EVIDENCE_INTEGRITY" in {g.code for g in tr.gaps}
    assert _methods(tr, "REQ-2")["Inspection"] == "manual"
    assert any(rec.stem in p for p in assess.check(mini))


def test_a_requirement_verified_only_by_inspection_becomes_verified(mini, tmp_path):
    sdoc = mini.dir / "requirements" / "mini.sdoc"
    sdoc.write_text(sdoc.read_text().replace("VERIFICATION: Test\nTITLE: Brake command",
                                             "VERIFICATION: Inspection\nTITLE: Brake command"))
    for t in (mini.system_root / "tests").glob("test_*.py"):          # no linked tests
        t.write_text(t.read_text().replace('@pytest.mark.verifies("REQ-2")', ""))
    commit_all(mini.system_root)
    assert status(build(mini), "REQ-2") == "manual"
    _record(mini, tmp_path)
    assert status(build(mini), "REQ-2") == "verified"


def test_an_inspection_of_a_method_the_requirement_does_not_declare_is_flagged(mini, tmp_path):
    _record(mini, tmp_path)                                  # REQ-2 declares only Test
    tr = build(mini)
    assert "METHOD_UNDECLARED" in gap_codes(tr, "REQ-2")
    assert "Inspection" not in _methods(tr, "REQ-2")


def test_two_attachments_with_the_same_name_are_both_kept(mini, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "notes.md").write_text("one\n")
    (tmp_path / "b" / "notes.md").write_text("two\n")
    p = evidence.record_manual(mini, "REQ-2", STATEMENT, "Inspection", "pass",
                               [tmp_path / "a" / "notes.md", tmp_path / "b" / "notes.md"],
                               "s", "n", "r")
    raw = sorted(f.name for f in (mini.evidence_dir / "raw" / p.stem).iterdir())
    assert raw == ["1-notes.md", "notes.md"]


@pytest.mark.parametrize("kwargs, err", [
    ({"files": []}, "attach at least one file"),
    ({"outcome": "maybe"}, "pass or fail"),
    ({"method": "Test"}, "method must be"),
    ({"summary": " "}, "required"),
])
def test_incomplete_records_are_refused(mini, tmp_path, kwargs, err):
    report = tmp_path / "r.md"
    report.write_text("x\n")
    args = dict(uid="REQ-2", statement=STATEMENT, method="Inspection", outcome="pass",
                files=[report], summary="s", name="n", role="r")
    args.update(kwargs)
    with pytest.raises(ValueError, match=err):
        evidence.record_manual(mini, **args)


def test_the_assessment_pins_the_inspection(mini, tmp_path):
    _inspected(mini)
    evidence.run_tests(mini)
    rec = _record(mini, tmp_path)
    a = assess.create(mini, build(mini), [], "t", [])
    import json
    pinned = {e["id"] for e in json.loads(a.read_text())["evidence_used"]}
    assert rec.stem in pinned
    assert assess.check(mini) == []


def test_inspections_cannot_be_recorded_without_a_terminal(mini, tmp_path):
    _inspected(mini)
    report = tmp_path / "r.md"
    report.write_text("x\n")
    r = subprocess.run([sys.executable, "-m", "groundcase.cli", "--case", str(mini.dir), "record",
                        "REQ-2", "--file", str(report)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 2
    assert "interactive terminal" in r.stderr
    assert not list(mini.evidence_dir.glob("EV-*inspection*")) if mini.evidence_dir.exists() else True


def test_records_made_within_one_second_keep_their_order(mini, tmp_path, monkeypatch):
    from datetime import datetime, timezone
    frozen = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(evidence, "_now", lambda: frozen)   # both IDs get the same second
    report = tmp_path / "r.md"
    report.write_text("x\n")
    first = evidence.record_manual(mini, "REQ-2", STATEMENT, "Inspection", "fail", [report], "s", "n", "r")
    second = evidence.record_manual(mini, "REQ-2", STATEMENT, "Inspection", "pass", [report], "s", "n", "r")
    assert second.stem == first.stem + "-2"              # same second, so the ID gets a suffix
    newest = evidence.latest_manual(evidence.load_all(mini))[("REQ-2", "Inspection")]
    assert newest["id"] == second.stem
