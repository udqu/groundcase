# Groundcase

**Requirements-to-evidence traceability, and AI agent skills, for engineering autonomous systems.**

Groundcase answers one question with evidence instead of opinion:

> *Which requirements are not adequately verified, and why?*

It links every requirement to the hazards it mitigates, the code that implements it, the
tests and simulation campaigns that verify it, and the exact evidence those produced. Then
it tells you, deterministically, where the chain breaks. Agent skills work on top of that
graph to find what a machine can't: a test that doesn't really check what the requirement
says, a threshold with no stated conditions, a scenario nobody has run.

Agents prepare evidence and find gaps. **They never certify, approve or release anything.**
Decisions are recorded only by a person, from an interactive terminal.

> Status: early (v0.1). The core is domain-neutral; domain knowledge lives in packs.

**New here? Start with the [tutorial](examples/tutorial/TUTORIAL.md).** In about 90 minutes it
takes a small warehouse robot from "some requirements and some tests" to an evidence-backed
assessment, and shows every feature along the way. Every term is in the
[glossary](examples/tutorial/GLOSSARY.md).

| Example | What it is |
|---|---|
| [examples/tutorial](examples/tutorial) | **stopbot**, a tiny warehouse robot built for learning: everything runs in seconds |
| [examples/drone_track](examples/drone_track) | A vision-based drone pursuit system ([drone_track](../drone_track)) assessed for real over a week |

## Design

| Layer | What it does | Uses an LLM? |
|---|---|---|
| **Authored artefacts** | Requirements and hazards in [StrictDoc](https://strictdoc.readthedocs.io) `.sdoc` files, in git | no |
| **Links** | `@pytest.mark.verifies("REQ-1")` on tests; `IMPLEMENTED_IN` paths; parent and `Mitigates` relations | no |
| **Evidence** | Test runs and simulation campaigns, each pinned to a commit, with hashes of uncommitted files and raw outputs | no |
| **Trace engine** | Builds the graph and computes the gaps | **no** |
| **Skills** | Interpret the graph, read the tests, write cited findings, red-team them | yes |
| **Assessments** | Freeze graph, evidence hashes, findings and model IDs into a reproducible record | no |
| **Decisions** | Human only; pinned to the assessment by hash | no (blocked for agents) |

Three rules hold the design together:

1. **Facts come from tools, judgment from agents.** Coverage, staleness and pass/fail are computed, never generated.
2. **Every finding cites something checkable.** `groundcase findings validate` rejects any citation (file and line, test, evidence record, gap) that doesn't resolve.
3. **Evidence knows what it ran on.** A test that passed before the code changed doesn't count as passing now.

## Quick start

```bash
python -m venv .venv && .venv/bin/pip install -e '.[test]'
groundcase init my-case --system path/to/your/repo   # start a case for your own system
cd examples/drone_track                              # or explore the full-size example

groundcase trace                   # requirements, statuses and gaps (Markdown)
groundcase show SYS-06             # one requirement: links, criteria, measured values, gaps
groundcase verify                  # run the system's tests, record evidence (~5 min here)
groundcase campaign run loop       # run a simulation campaign, record evidence (~15 min)
groundcase campaign import detect ../../../drone_track/runs/eval/detect.json   # bring in existing results
groundcase trace --fail-on high    # CI gate: exit 1 on any high-severity gap
groundcase safety-case --out safety-case.md   # hazards -> requirements -> evidence diagram
groundcase assess --findings findings/*.json --assume "..."  # freeze a reproducible assessment
groundcase check                   # integrity of evidence, assessments and decisions
groundcase decide AS-...           # a human records a decision (interactive only)
```

Then, in Claude Code from this folder, ask for example *"which requirements aren't adequately
verified?"*. The [verification-gaps](skills/verification-gaps/SKILL.md) skill picks it up.

## Concepts

### A case

A folder holding `groundcase.toml` and one system's assurance artefacts:

```
examples/drone_track/
  groundcase.toml          system root, test command, campaigns
  requirements/*.sdoc      hazards, system and subsystem requirements (authored)
  evidence/                EV-*.json records + raw outputs (generated)
  findings/                skill output (generated, validated)
  assessments/             AS-*.json + .md (generated)
  decisions/               D-*.json (human only)
```

The system itself stays in its own repository. Groundcase reads it and runs its tests and
simulations, but never imports it.

### Requirements (StrictDoc)

```
[REQUIREMENT]
UID: SYS-06
TIER: System
VERIFICATION: Test, Simulation
TITLE: Separation from an intruder
STATEMENT: >>>
In separation mode the system shall keep an intruder beyond the 30 m minimum distance
for at least 99% of the time after the first 5 s.
<<<
ACCEPTANCE: >>>
loop / separate (vision) / too_close <= 0.01
<<<
IMPLEMENTED_IN: >>>
src/drone_track/control/guidance.py
<<<
RELATIONS:
- TYPE: Parent
  VALUE: HAZ-04
  ROLE: Mitigates
```

The grammar ([groundcase.sgra](src/groundcase/grammar/groundcase.sgra)) defines `HAZARD` and
`REQUIREMENT`. StrictDoc validates every document (fields, choices, link targets) before
Groundcase reads it, and still gives you its HTML views and ReqIF export
(`strictdoc export --formats html,reqif-sdoc requirements`).

### Acceptance criteria

```
<campaign> / <row glob> / <metric> <op> <number>
loop / * (vision) / in_view >= 0.99
```

Checked against the campaign's JSON result (`{row: {metric: value}}`). A glob that matches no
rows is an error, never a pass.

Design campaign rows around the conditions your requirements name. If a campaign pools
scenarios into one row per mode, no criterion can target a single scenario ("separation
against fast intruders"); give such conditions their own rows or their own campaign.

### Gaps

| Code | Meaning |
|---|---|
| `UNMITIGATED_HAZARD` | no requirement mitigates the hazard |
| `NO_TEST` / `NO_ACCEPTANCE_CRITERIA` | a declared method has nothing behind it |
| `NOT_RUN` | links exist but no evidence covers them |
| `FAILING` | a linked test failed or a criterion is violated (with the rows and values) |
| `STALE_EVIDENCE` | relevant files changed since the evidence was produced |
| `UNCOMMITTED_EVIDENCE` | evidence came from uncommitted code, so it can't be reproduced from any commit |
| `UNTRUSTED_PROVENANCE` | evidence was imported; the commit that produced it is unknown |
| `EVIDENCE_INTEGRITY` | a raw output no longer matches its recorded hash |
| `BAD_CRITERION`, `DANGLING_LINK`, `BROKEN_LINK`, `ORPHAN`, … | traceability defects |

Severity rises to **high** when the requirement traces to a hazard.

### Safety-case view

`groundcase safety-case` renders the safety-relevant part of the trace as a GSN-style
argument in Mermaid (GitHub draws it inline): hazards, the requirements that mitigate them,
derived requirements, and their evidence, each coloured by its computed status. See the
[drone_track safety case](examples/drone_track/safety-case.md).

### Skills

| Skill | Finds |
|---|---|
| [verification-gaps](skills/verification-gaps/SKILL.md) | evidence that exists but doesn't support the requirement (scope, threshold, coverage, margin) |
| [requirements-audit](skills/requirements-audit/SKILL.md) | ambiguity, untestable wording, missing conditions, derivation gaps |
| [scenario-to-sim](skills/scenario-to-sim/SKILL.md) | runnable scenarios and acceptance criteria for unverified requirements |

Skills use the Agent Skills format (`SKILL.md`), and all their facts come from the
`groundcase` CLI, so they aren't tied to one agent vendor. Findings follow
[docs/findings.md](docs/findings.md).

### Domain packs

[domains/uas/pack.toml](domains/uas/pack.toml) holds hazard categories, standards references
(SORA, ASTM F3269, UL 4600, DO-330) and scenario dimensions for small UAS;
[domains/ground-robot/pack.toml](domains/ground-robot/pack.toml) does the same for mobile ground
robots (ISO 3691-4, ANSI/RIA R15.08, ISO 13849, IEC 61508). Packs inform
skills. They don't change how the core computes gaps, and referencing a standard doesn't make
a case compliant with it.

## Guardrails on decisions

- `groundcase decide` refuses to run without an interactive terminal.
- `.claude/settings.json` denies agents writes to `decisions/` and the `decide` command.
- Each decision pins its assessment by sha256, and `groundcase check` reports any edit made afterwards.

These are guardrails, not a security boundary. The real control is review of `decisions/` in
version control, ideally with signed commits.

## Roadmap

- Simulation evidence for the remaining drone_track requirements; Blender-rendered clips as a second campaign.
- More requirement adapters: ReqIF import (DOORS, Polarion), Doorstop, plain YAML.
- More test adapters: ctest/gtest and ROS 2 `launch_testing` through JUnit XML.
- Skills: `safety-review`, `release-readiness` (an evidence summary, never a go/no-go).
- Automotive domain pack (ISO 26262, ISO 21448, UL 4600) with a small example case.
- GitHub Action for the CI gate; PyPI release.

## Licence

Apache License 2.0: see [LICENSE](LICENSE) and [NOTICE](NOTICE). Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Development

```bash
.venv/bin/pytest -q     # builds a throwaway git repo per test as the system under assessment
```
