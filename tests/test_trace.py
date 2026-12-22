import json
import subprocess

import pytest

from conftest import commit_all, gap_codes, mini_case_in, status, write_json
from groundcase import assess, criteria, evidence
from groundcase.findings import validate as validate_findings
from groundcase.trace import build


# --- structure, before any evidence ---------------------------------------
def test_structural_gaps_are_found_without_running_anything(mini):
    tr = build(mini)
    assert "UNMITIGATED_HAZARD" in gap_codes(tr, "HAZ-2")
    assert "UNMITIGATED_HAZARD" not in gap_codes(tr, "HAZ-1")
    assert {"NO_TEST", "ORPHAN"} <= gap_codes(tr, "REQ-3")
    assert "NO_ACCEPTANCE_CRITERIA" in gap_codes(tr, "REQ-4")
    assert "DANGLING_LINK" in gap_codes(tr, "tests/test_brake.py::test_dangling")
    assert tr.unlinked_tests == ["tests/test_brake.py::test_unlinked"]
    assert status(tr, "REQ-2") == "unverified"


def test_safety_relevance_propagates_down_from_a_hazard(mini):
    tr = build(mini)
    safe = {s.uid: s.safety_related for s in tr.statuses}
    assert safe == {"REQ-1": True, "REQ-2": True, "REQ-3": False, "REQ-4": False}
    no_test = next(g for g in tr.gaps if g.id == "NO_TEST:REQ-3")
    assert no_test.severity == "medium"             # not safety-related


def test_gap_ids_are_deterministic(mini):
    assert [g.id for g in build(mini).gaps] == [g.id for g in build(mini).gaps]


# --- test evidence ----------------------------------------------------------
def test_passing_tests_on_a_clean_commit_verify_the_requirement(mini):
    evidence.run_tests(mini)
    tr = build(mini)
    assert status(tr, "REQ-2") == "verified"
    assert not gap_codes(tr, "REQ-2")


def test_a_failing_parametrised_case_fails_the_requirement(mini):
    (mini.system_root / "src" / "brake.py").write_text("def brake(x):\n    return x\n")
    commit_all(mini.system_root)
    evidence.run_tests(mini)
    tr = build(mini)
    assert status(tr, "REQ-2") == "failing"
    assert "FAILING" in gap_codes(tr, "REQ-2")


def test_changing_implementation_after_the_run_makes_evidence_stale(mini):
    evidence.run_tests(mini)
    (mini.system_root / "src" / "brake.py").write_text("def brake(x):\n    return min(x, 0.9)\n")
    tr = build(mini)                                 # uncommitted change
    assert status(tr, "REQ-2") == "weak"
    stale = next(g for g in tr.gaps if g.code == "STALE_EVIDENCE")
    assert "src/brake.py" in stale.message
    commit_all(mini.system_root)                     # and still stale once committed
    assert "STALE_EVIDENCE" in gap_codes(build(mini), "REQ-2")


def test_unrelated_changes_do_not_make_evidence_stale(mini):
    evidence.run_tests(mini)
    (mini.system_root / "README.md").write_text("docs\n")
    commit_all(mini.system_root)
    assert status(build(mini), "REQ-2") == "verified"


def test_evidence_from_uncommitted_code_is_flagged(mini):
    (mini.system_root / "src" / "brake.py").write_text(
        "def brake(x):\n    return min(x, 1.0)  # tweak\n")
    evidence.run_tests(mini)
    tr = build(mini)
    assert "UNCOMMITTED_EVIDENCE" in gap_codes(tr, "REQ-2")
    assert status(tr, "REQ-2") == "weak"


# --- campaigns and acceptance criteria -------------------------------------
def test_campaign_criteria_pass_and_fail(mini):
    evidence.run_campaign(mini, "stop")
    tr = build(mini)
    assert status(tr, "REQ-1") == "verified"
    crit = next(s for s in tr.statuses if s.uid == "REQ-1").criteria[0]
    assert crit["passed"] and crit["detail"] == "2/2 rows pass"


def test_failing_criterion_reports_the_rows_and_values(mini):
    # Point REQ-1 at a campaign that stops in 12/13 m.
    p = mini.requirement_paths[0] / "mini.sdoc"
    p.write_text(p.read_text().replace("stop / * / distance", "stopbad / * / distance"))
    evidence.run_campaign(mini, "stopbad")
    tr = build(mini)
    g = next(g for g in tr.gaps if g.subject == "REQ-1" and g.code == "FAILING")
    assert "2/2 rows fail" in g.message and "dry: 12" in g.message
    assert status(tr, "REQ-1") == "failing"


def test_a_criterion_matching_no_rows_is_an_error_not_a_pass(mini):
    p = mini.requirement_paths[0] / "mini.sdoc"
    p.write_text(p.read_text().replace("stop / * / distance", "stop / snow / distance"))
    evidence.run_campaign(mini, "stop")
    tr = build(mini)
    assert "BAD_CRITERION" in gap_codes(tr, "REQ-1")
    assert status(tr, "REQ-1") == "unverified"


def test_imported_results_never_count_as_fully_trusted(mini, tmp_path):
    f = write_json(tmp_path / "stop.json", {"dry": {"distance": 5.0}})
    evidence.import_campaign(mini, "stop", f)
    tr = build(mini)
    assert "UNTRUSTED_PROVENANCE" in gap_codes(tr, "REQ-1")
    assert status(tr, "REQ-1") == "weak"


@pytest.mark.parametrize("text,ok", [
    ("loop / * (vision) / in_view >= 0.99", True),
    ("loop / a / m == 0", True),
    ("loop / a / m => 1", False),
    ("loop a m <= 1", False),
    ("loop / a / m <= x", False),
])
def test_criterion_syntax(text, ok):
    if ok:
        criteria.parse(text)
    else:
        with pytest.raises(criteria.CriterionError):
            criteria.parse(text)


# --- integrity --------------------------------------------------------------
def test_tampered_raw_evidence_is_detected_and_not_used(mini):
    p = evidence.run_tests(mini)
    rec = json.loads(p.read_text())
    junit = mini.evidence_dir / rec["raw"][0]["path"]
    junit.write_text(junit.read_text() + "<!-- edited -->")
    tr = build(mini)
    assert any(g.code == "EVIDENCE_INTEGRITY" for g in tr.gaps)
    assert status(tr, "REQ-2") == "unverified"
    assert assess.check(mini)


# --- findings ---------------------------------------------------------------
def _findings(*evidence_refs, subjects=("REQ-2",)):
    return {"schema": "groundcase/findings/v1",
            "produced_by": {"skill": "t", "skill_version": "0", "model": "m"},
            "findings": [{"id": "F-001", "title": "t", "severity": "low", "category": "other",
                          "claim": "c", "subjects": list(subjects),
                          "evidence": [dict(type=t, ref=r) for t, r in evidence_refs],
                          "challenge": {"status": "survived", "note": "n"}}]}


def test_findings_with_resolvable_citations_are_accepted(mini):
    tr = build(mini)
    doc = _findings(("file", "src/brake.py:2"), ("test", "tests/test_brake.py::test_brake_saturates"),
                    ("gap", "NO_TEST:REQ-3"), ("item", "REQ-1"))
    assert validate_findings(doc, tr, set()) == []


@pytest.mark.parametrize("refs,subjects,expect", [
    ([("file", "src/brake.py:99")], ("REQ-2",), "out of range"),
    ([("file", "src/nope.py")], ("REQ-2",), "not found"),
    ([("test", "tests/test_brake.py::test_imaginary")], ("REQ-2",), "not found"),
    ([("gap", "NO_TEST:REQ-2")], ("REQ-2",), "not reported"),
    ([("evidence", "EV-20990101T000000Z-x")], ("REQ-2",), "not found"),
    ([("item", "REQ-1")], ("REQ-2",), "cites only requirement IDs"),
    ([("file", "src/brake.py")], ("REQ-42",), "not a requirement"),
])
def test_findings_with_unresolvable_citations_are_rejected(mini, refs, subjects, expect):
    errs = validate_findings(_findings(*refs, subjects=subjects), build(mini), set())
    assert any(expect in e for e in errs), errs


# --- assessments and decisions -----------------------------------------------
def test_assessment_pins_evidence_and_detects_later_edits(mini):
    evidence.run_tests(mini)
    tr = build(mini)
    p = assess.create(mini, tr, [], "t", ["assumption A"])
    rec = json.loads(p.read_text())
    assert rec["system"]["commit"] == tr.head and rec["evidence_used"]
    assert assess.check(mini) == []
    ev = mini.evidence_dir / f"{rec['evidence_used'][0]['id']}.json"
    ev.write_text(ev.read_text().replace('"passed"', '"passed" '))
    assert any("changed after the assessment" in m for m in assess.check(mini))


def test_decisions_cannot_be_recorded_without_a_terminal(mini):
    p = assess.create(mini, build(mini), [], None, [])
    with pytest.raises(PermissionError):
        assess.decide(mini, p.stem)


def test_cli_trace_fail_on_gives_a_ci_exit_code(mini):
    import sys
    r = subprocess.run([sys.executable, "-m", "groundcase.cli", "--case", str(mini.dir),
                        "trace", "--fail-on", "high"], capture_output=True, text=True)
    assert r.returncode == 1, r.stderr


def test_uncommitted_evidence_goes_stale_once_that_file_changes_again(mini):
    f = mini.system_root / "src" / "brake.py"
    f.write_text("def brake(x):\n    return min(x, 1.0)  # tweak\n")
    evidence.run_tests(mini)
    f.write_text("def brake(x):\n    return min(x, 0.5)\n")
    assert "STALE_EVIDENCE" in gap_codes(build(mini), "REQ-2")


def test_safety_case_view_shows_hazards_requirements_and_status(mini):
    from groundcase.safetycase import markdown as sc
    evidence.run_tests(mini)
    md = sc(build(mini))
    assert "```mermaid" in md
    assert "HAZ_1 --> REQ_1" in md and "REQ_1 --> REQ_2" in md
    assert "HAZ_2{{" in md and ":::unmitigated" in md
    assert "REQ_2[" in md and ":::verified" in md
    assert "REQ_3[" not in md                       # not safety-related: not in the argument


# --- citation pinning and roots ----------------------------------------------
def test_a_quote_pins_a_file_citation_and_reports_where_the_text_moved(mini):
    tr = build(mini)
    ok = _findings(("file", "src/brake.py:2"))
    ok["findings"][0]["evidence"][0]["quote"] = "return min(x,   1.0)"   # whitespace-insensitive
    assert validate_findings(ok, tr, set()) == []
    moved = _findings(("file", "src/brake.py:1"))
    moved["findings"][0]["evidence"][0]["quote"] = "return min(x, 1.0)"
    errs = validate_findings(moved, tr, set())
    assert any("appears at line 2" in e for e in errs), errs
    gone = _findings(("file", "src/brake.py"))
    gone["findings"][0]["evidence"][0]["quote"] = "return max(x"
    assert any("does not appear anywhere" in e for e in validate_findings(gone, tr, set()))


def test_quotes_are_refused_on_citations_they_cannot_check(mini):
    doc = _findings(("file", "src/brake.py"), ("gap", "NO_TEST:REQ-3"))
    doc["findings"][0]["evidence"][1]["quote"] = "anything"
    assert any("only checked on file citations" in e for e in validate_findings(doc, build(mini), set()))


def test_extra_citation_roots_make_shared_files_citable(mini, tmp_path):
    shared = tmp_path / "shared"
    (shared / "domains").mkdir(parents=True)
    (shared / "domains" / "pack.toml").write_text('hazard_categories = ["flyaway"]\n')
    doc = _findings(("file", "domains/pack.toml:1"))
    assert any("not found" in e for e in validate_findings(doc, build(mini), set()))
    cfg = mini.dir / "groundcase.toml"
    cfg.write_text(cfg.read_text() + '\n[citations]\nextra_roots = ["../shared"]\n')
    from groundcase.config import load_case
    assert validate_findings(doc, build(load_case(mini.dir)), set()) == []


def test_a_moved_quote_points_at_its_line_even_for_a_multi_line_citation(mini):
    (mini.system_root / "src" / "brake.py").write_text("\n" * 10 + "def brake(x):\n    return min(x, 1.0)\n")
    doc = _findings(("file", "src/brake.py:1-5"))
    doc["findings"][0]["evidence"][0]["quote"] = "return min(x, 1.0)"
    errs = validate_findings(doc, build(mini), set())
    assert any("appears at line 12" in e and "more" not in e for e in errs), errs


def test_python_bytecode_caches_do_not_make_evidence_stale(mini):
    evidence.run_tests(mini)
    cache = mini.system_root / "src" / "__pycache__"
    cache.mkdir(exist_ok=True)
    (cache / "brake.cpython-311.pyc").write_bytes(b"\x00")
    assert status(build(mini), "REQ-2") == "verified"


def test_a_system_in_a_subfolder_of_a_repository_is_traced_correctly(tmp_path):
    """Monorepo: git reports paths from the repository root, not the system folder."""
    import shutil
    from conftest import git as run_git
    from groundcase.config import load_case
    mono = tmp_path / "mono"
    mono.mkdir()
    run_git(mono, "init", "-q")
    (mono / "other").mkdir()
    (mono / "other" / "x.txt").write_text("x\n")
    case = mini_case_in(mono / "robots" / "brakes", tmp_path / "case2")
    commit_all(mono, "initial")
    evidence.run_tests(case)
    assert status(build(case), "REQ-2") == "verified"
    (mono / "other" / "x.txt").write_text("changed\n")          # outside the system: irrelevant
    assert status(build(case), "REQ-2") == "verified"
    (mono / "robots" / "brakes" / "src" / "brake.py").write_text("def brake(x):\n    return x\n")
    tr = build(case)
    assert "STALE_EVIDENCE" in gap_codes(tr, "REQ-2")
    assert "src/brake.py" in next(g for g in tr.gaps if g.code == "STALE_EVIDENCE").message


def test_a_shallow_clone_names_itself_as_the_reason_evidence_is_stale(mini):
    evidence.run_tests(mini)
    (mini.system_root / "README").write_text("later commit\n")
    commit_all(mini.system_root)
    full = mini.system_root.with_name("system-full")
    mini.system_root.rename(full)                    # the case still points at ../system
    subprocess.run(["git", "clone", "-q", "--depth", "1", full.as_uri(), str(mini.system_root)],
                   check=True, capture_output=True)
    stale = next(g for g in build(mini).gaps if g.code == "STALE_EVIDENCE")
    assert "shallow clone" in stale.message and "fetch-depth: 0" in stale.message
