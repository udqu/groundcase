# Groundcase glossary

Every term, status, gap code and command, with where you meet it in the [tutorial](TUTORIAL.md)
("ch. N").

## The pieces

| Term | Definition | Tutorial |
|---|---|---|
| **System** | The software being assessed, in its own git repository. Groundcase reads it, runs its tests and campaigns, and never imports it. | ch. 1 |
| **Case** | The folder holding everything Groundcase knows about one system: `groundcase.toml`, requirements, evidence, findings, assessments, decisions. Created with `groundcase init`. | ch. 2 |
| **groundcase.toml** | The case configuration: system root, source and test folders, test command, campaigns, citation roots, domain. | ch. 2 |
| **Sources** | Folders of the system's code (`sources = [...]`). Any change in them makes campaign evidence stale. | ch. 2, 6 |
| **Requirement** | A `[REQUIREMENT]` in a StrictDoc `.sdoc` file: a UID, tier, verification methods, title and statement, optionally acceptance criteria, `IMPLEMENTED_IN`, rationale and relations. | ch. 2 |
| **Hazard** | A `[HAZARD]`: something the system could do that leads to harm, with a severity (Catastrophic, Hazardous, Major, Minor). | ch. 2 |
| **Tier** | `System` (what the whole system must do) or `Subsystem` (what a part must do, derived from a system requirement). | ch. 2 |
| **Verification method** | How a requirement must be shown: **Test** and **Simulation** are checked automatically; **Analysis** and **Inspection** need a human record. | ch. 2, 3 |
| **Acceptance criterion** | One line in `ACCEPTANCE`: `<campaign> / <row glob> / <metric> <op> <number>`. Every matching row must satisfy it. A glob matching no row is an error, never a pass. | ch. 2, 5, 11 |
| **IMPLEMENTED_IN** | The code files (optionally `file::symbol`) implementing a requirement; used to decide which code changes make its test evidence stale. | ch. 2, 6, 11 |
| **RATIONALE** | Where a requirement or threshold comes from. Convention: "Owner decision, <date>" when the accountable person chose the value. | ch. 2, 7 |
| **Relation: Parent** | A subsystem requirement derives from a system requirement. | ch. 2 |
| **Relation: Mitigates** | `TYPE: Parent` with `ROLE: Mitigates`: a requirement mitigates a hazard. | ch. 2, 7 |
| **Safety-related (⚠)** | A requirement that traces up to a hazard through Parent and Mitigates relations. Its gaps are rated high. | ch. 3 |
| **verifies marker** | `@pytest.mark.verifies("ID", ...)` on a test function or class, or `pytestmark = pytest.mark.verifies(...)` for a whole module. Read statically, without running tests. | ch. 4 |
| **Unlinked test** | A test with no `verifies` marker. Listed in the trace; not an error. | ch. 3 |
| **Campaign** | A simulation or evaluation command configured in `groundcase.toml` that writes JSON shaped `{row: {metric: value}}`. | ch. 2, 5 |
| **Operating envelope** | The conditions requirements hold under, stated once in the requirements rather than implied by the test suite. | ch. 13 |

## Evidence

| Term | Definition | Tutorial |
|---|---|---|
| **Evidence record** | `evidence/EV-<time>-<kind>.json`: one test run or campaign, pinned to the system commit, with uncommitted files and their hashes, the requirements fingerprint, command, environment, results, and raw outputs with sha256. | ch. 5 |
| **Test run** | Evidence from `groundcase verify`: the system's test command with JUnit output. Parametrised cases are folded into their test function. | ch. 5 |
| **Executed evidence** | Produced by Groundcase itself, so the system state is known. | ch. 5 |
| **Imported evidence** | Produced elsewhere and brought in with `groundcase campaign import`; its producing commit is unknown, so it is never fully trusted. | ch. 11 |
| **Recorded evidence** | A human-reviewed analysis or inspection, recorded with `groundcase record`: who, the outcome, a summary, the attached report (hashed), the commit, and the requirement's wording. Stale when the requirement's code or wording changes. | ch. 10 |
| **Provenance** | Whether evidence was executed or imported. | ch. 11 |
| **Requirements fingerprint** | A sha256 over all requirement files, recorded with evidence and assessments: which version of the requirements was assessed. | ch. 5, 10 |
| **Stale evidence** | Evidence whose relevant files changed after it was produced. Python bytecode caches are ignored. | ch. 6 |
| **Latest evidence** | For each campaign, and for tests, the trace uses the newest record. | ch. 6 |

## Trace, statuses and gaps

| Term | Definition | Tutorial |
|---|---|---|
| **Trace engine** | `groundcase trace`: builds the graph and computes statuses and gaps. Deterministic; no AI involved. | ch. 3 |
| **Gap** | A computed problem in the requirement–evidence chain. ID `CODE:SUBJECT[#n]`, stable so findings can cite it. | ch. 3 |
| **Severity** | `high`, `medium`, `low` or `info`. Gaps on safety-related requirements are raised to high. | ch. 3 |

**Statuses** (per requirement)

| Status | Meaning | Tutorial |
|---|---|---|
| **verified** ✅ | Every automatic method (Test, Simulation) passes on fresh, trusted evidence. | ch. 5 |
| **weak** 🟡 | Every automatic method passes, but some evidence is stale, uncommitted or imported. | ch. 6, 11 |
| **partial** 🟠 | Some methods pass; others have no evidence yet. | ch. 5 |
| **failing** ❌ | A linked test failed or an acceptance criterion is violated. | ch. 5 |
| **unverified** ⬜ | No method has passing evidence. | ch. 3 |
| **manual** 📝 | Only Analysis or Inspection, and none recorded yet. | ch. 3 |

**Method states** (per method of a requirement): `pass`, `weak`, `fail`, `not-run`, `missing`
(no test or criterion at all), `manual`.

**Gap codes**

| Gap | Meaning | Tutorial |
|---|---|---|
| `NOT_RUN` | Links exist but no evidence covers them (or the test was skipped or absent from the run). | ch. 3 |
| `NO_TEST` | VERIFICATION lists Test, but no test is linked. | ch. 3, 4 |
| `NO_ACCEPTANCE_CRITERIA` | VERIFICATION lists Simulation, but there is no ACCEPTANCE criterion. | ch. 11 |
| `FAILING` | A linked test failed, or a criterion fails (the message names rows and values). | ch. 5 |
| `STALE_EVIDENCE` | It passed, but relevant files changed since. | ch. 6 |
| `UNCOMMITTED_EVIDENCE` | It passed on uncommitted code, so it is reproducible from no commit. | ch. 11 |
| `UNTRUSTED_PROVENANCE` | It passes only on imported evidence. | ch. 11 |
| `EVIDENCE_INTEGRITY` | A raw output no longer matches its recorded hash; the record is not used. | ch. 11 |
| `BAD_CRITERION` | A criterion that can't be parsed, names an unconfigured campaign, matches no rows, or names a missing metric. | ch. 11 |
| `UNMITIGATED_HAZARD` | No requirement mitigates the hazard. | ch. 3, 7 |
| `ORPHAN` | A subsystem requirement derives from nothing. | ch. 11 |
| `WRONG_RELATION` | A hazard linked as a plain parent instead of with `ROLE: Mitigates`. | ch. 11 |
| `DANGLING_LINK` | A test claims to verify an ID that doesn't exist. | ch. 11 |
| `WRONG_LINK_TARGET` | A test claims to verify a hazard. | ch. 11 |
| `BROKEN_LINK` | `IMPLEMENTED_IN` names a file that doesn't exist. | ch. 11 |
| `METHOD_UNDECLARED` | Tests or criteria exist for a method that VERIFICATION doesn't list. | ch. 11 |
| `NO_IMPLEMENTATION_LINK` | A subsystem requirement without `IMPLEMENTED_IN` (info). | ch. 11 |
| `MANUAL_EVIDENCE_REQUIRED` | An Analysis or Inspection not yet recorded with `groundcase record` (info). | ch. 3, 10 |

## Review and decision

| Term | Definition | Tutorial |
|---|---|---|
| **Finding** | A claim about the requirements or evidence, in a findings JSON file, with severity, category, subjects, citations, recommendation and challenge result. Written by a person or a skill. | ch. 9 |
| **Citation** | Evidence for a finding: `item` (an ID), `file` (`path[:line[-line]]`), `test` (node ID), `evidence` (an EV- record) or `gap` (a gap ID). At least one must be other than `item`. | ch. 9 |
| **Quote** | Optional text on a `file` citation that must appear in the cited lines. Pins the citation, so it fails, and says where the text went, if the code moves. | ch. 9 |
| **Extra citation roots** | `[citations] extra_roots` in `groundcase.toml`: further folders findings may cite, such as Groundcase's domain packs. | ch. 9 |
| **Challenge** | The recorded attempt to disprove a finding before keeping it: `survived` or `revised`. | ch. 9 |
| **produced_by** | Which skill (and version) and which model, or which person, produced the findings. | ch. 9 |
| **Domain pack** | `domains/<name>/pack.toml`: hazard categories, standards references and scenario dimensions for a domain (e.g. `uas`, `ground-robot`). Informs skills; never changes how gaps are computed; citing a standard doesn't make a case compliant. | ch. 9, 12 |
| **Skill** | Instructions for an AI agent: **verification-gaps**, **requirements-audit**, **scenario-to-sim**. Facts come from the CLI; findings go through the validator. | ch. 12 |
| **Assessment** | `assessments/AS-<time>.json` and `.md`: a frozen snapshot of commit, fingerprint, evidence used (by hash), statuses, gaps, findings and assumptions. Recommends and authorises nothing. | ch. 10 |
| **Decision** | `decisions/D-<time>.json`: an accountable person's answer to an assessment (accept, accept-with-conditions, reject, defer), pinned to it by hash. Recorded only from an interactive terminal. | ch. 10 |
| **Integrity check** | `groundcase check`: raw evidence matches its hashes, assessments match their evidence, decisions match their assessments. | ch. 10, 11 |
| **Guardrail** | The decision protections (terminal-only, agent permissions, hash pinning). They prevent accidents, not determined misuse; version-control review is the real control. | ch. 10 |
| **Safety-case view** | `groundcase safety-case`: hazards → mitigating requirements → derived requirements → evidence, as a Mermaid diagram coloured by computed status. | ch. 8 |
| **CI gate** | `groundcase trace --fail-on <severity>`: exit 1 when any gap is at least that severe. | ch. 13 |

## Commands

| Command | What it does | Tutorial |
|---|---|---|
| `groundcase init <case> --system <repo>` | Create a case. | ch. 2 |
| `groundcase items [--json]` | List requirements and hazards. | ch. 2 |
| `groundcase trace [--json] [--all] [--out F] [--fail-on S]` | Build the trace and report statuses and gaps. | ch. 3 |
| `groundcase show <ID>` | One requirement or hazard: links, tests, criteria, values, gaps. | ch. 3 |
| `groundcase verify [-- args]` | Run the system's tests and record evidence. | ch. 5 |
| `groundcase campaign run\|import\|list` | Run or import a campaign and record evidence; list campaigns. | ch. 5, 11, 13 |
| `groundcase findings validate <file>` | Check a findings file's schema and every citation. | ch. 9 |
| `groundcase assess [--findings F...] [--title T] [--assume A]` | Freeze an assessment. | ch. 10 |
| `groundcase record <REQ> --file F [--method M]` | Record a human-reviewed analysis or inspection, pass or fail (interactive only). | ch. 10 |
| `groundcase decide <AS-id>` | Record a human decision (interactive only). | ch. 10 |
| `groundcase check` | Verify integrity of evidence, assessments and decisions. | ch. 10 |
| `groundcase safety-case [--out F]` | Render the safety-case view. | ch. 8 |
| `groundcase grammar <folder>` | Copy the StrictDoc grammar into a folder. | ch. 13 |
