# Groundcase

[![CI](https://github.com/udqu/groundcase/actions/workflows/ci.yml/badge.svg)](https://github.com/udqu/groundcase/actions/workflows/ci.yml)

**Requirements-to-evidence traceability, and AI agent skills, for engineering autonomous systems.**

Groundcase answers one question with evidence instead of opinion:

> *Which requirements are not adequately verified, and why?*

It links every requirement to the hazards it mitigates, the code that implements it, the
tests and simulation campaigns that verify it, and the exact evidence those produced. Then
it tells you, deterministically, where the chain breaks. Agent skills work on top of that
graph to find what a machine can't: a test that doesn't really check what the requirement
says, a threshold with no stated conditions, a scenario nobody has run.

Agents prepare evidence and find gaps. **They never certify, approve or release anything.**
Decisions, analyses and inspections are recorded only by a person, from an interactive terminal.

> Status: early (v0.1). The core is domain-neutral; domain knowledge lives in packs.

**New here? Start with the [tutorial](https://github.com/udqu/groundcase/blob/main/examples/tutorial/TUTORIAL.md).** In about 90 minutes it
takes a small warehouse robot from "some requirements and some tests" to an evidence-backed
assessment, and shows every feature along the way. Every term is in the
[glossary](https://github.com/udqu/groundcase/blob/main/examples/tutorial/GLOSSARY.md).

| Example | What it is |
|---|---|
| [examples/tutorial](https://github.com/udqu/groundcase/tree/main/examples/tutorial) | **stopbot**, a tiny warehouse robot built for learning: everything runs in seconds |

## Design

| Layer | What it does | Uses an LLM? |
|---|---|---|
| **Authored artefacts** | Requirements and hazards in [StrictDoc](https://strictdoc.readthedocs.io) `.sdoc` files, in git | no |
| **Links** | `@pytest.mark.verifies("REQ-1")` on tests; `IMPLEMENTED_IN` paths; parent and `Mitigates` relations | no |
| **Evidence** | Test runs, simulation campaigns and human-recorded analyses and inspections, each pinned to a commit, with hashes of uncommitted files and raw outputs | no |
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
cd my-case

groundcase trace                   # requirements, statuses and gaps (Markdown)
groundcase show EX-REQ-1           # one requirement: links, criteria, measured values, gaps
groundcase verify                  # run the system's tests, record evidence
groundcase campaign run sim        # run a campaign declared in groundcase.toml, record evidence
groundcase campaign import sim results.json   # bring in results produced elsewhere
groundcase trace --fail-on high    # CI gate: exit 1 on any high-severity gap
groundcase safety-case --out safety-case.md   # hazards -> requirements -> evidence diagram
groundcase assess --findings findings/*.json --assume "..."  # freeze a reproducible assessment
groundcase check                   # integrity of evidence, assessments and decisions
groundcase record REQ-1 --file inspection.md   # a human records an inspection or analysis (interactive only)
groundcase decide AS-...           # a human records a decision (interactive only)
```

Then, in Claude Code from this folder, ask for example *"which requirements aren't adequately
verified?"*. The [verification-gaps](https://github.com/udqu/groundcase/blob/main/skills/verification-gaps/SKILL.md) skill picks it up.

## In CI (GitHub Actions)

The repository is also a GitHub Action. It traces the case, puts the full report in the job
summary, and fails the job when gaps of the chosen severity appear:

```yaml
jobs:
  groundcase:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0          # staleness checks need history; a shallow clone makes all evidence stale
      - uses: udqu/groundcase@main   # pin a release tag once one is published
        with:
          case: assurance         # folder holding groundcase.toml
          fail-on: high           # high | medium | low | info | none (report only)
          verify: "false"         # "true" runs the system's tests first (install its dependencies before)
```

Outputs: `high`, `medium`, `low` and `info` (gap counts), `report` (Markdown) and `json`
(the trace). Commit the case's `evidence/` folder so the gate sees what was recorded.

## Concepts

### A case

A folder holding `groundcase.toml` and one system's assurance artefacts:

```
my-case/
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
UID: SR-1
TIER: System
VERIFICATION: Test, Simulation
TITLE: Stop before obstacles
STATEMENT: >>>
On dry and wet floors, from any speed up to 1.5 m/s, the robot shall stop at least 0.2 m
before a static obstacle.
<<<
ACCEPTANCE: >>>
stopbot / dry-* / margin_min >= 0.2
stopbot / wet-* / margin_min >= 0.2
<<<
IMPLEMENTED_IN: >>>
stopbot/controller.py
<<<
RELATIONS:
- TYPE: Parent
  VALUE: HZ-1
  ROLE: Mitigates
```

The grammar ([groundcase.sgra](https://github.com/udqu/groundcase/blob/main/src/groundcase/grammar/groundcase.sgra)) defines `HAZARD` and
`REQUIREMENT`. StrictDoc validates every document (fields, choices, link targets) before
Groundcase reads it, and still gives you its HTML views and ReqIF export
(`strictdoc export --formats html,reqif-sdoc requirements`).

### Acceptance criteria

```
<campaign> / <row glob> / <metric> <op> <number>
stopbot / wet-* / margin_min >= 0.2
```

Checked against the campaign's JSON result (`{row: {metric: value}}`). A glob that matches no
rows is an error, never a pass.

Design campaign rows around the conditions your requirements name. If a campaign pools
scenarios into one row per mode, no criterion can target a single scenario ("stopping
on a wet floor"); give such conditions their own rows or their own campaign.

### Gaps

| Code | Meaning |
|---|---|
| `UNMITIGATED_HAZARD` | no requirement mitigates the hazard |
| `NO_TEST` / `NO_ACCEPTANCE_CRITERIA` | a declared method has nothing behind it |
| `NOT_RUN` | links exist but no evidence covers them |
| `FAILING` | a linked test failed, a criterion is violated (with the rows and values), or a recorded analysis or inspection found the requirement not met |
| `MANUAL_EVIDENCE_REQUIRED` | an analysis or inspection is declared but not yet recorded (info) |
| `STALE_EVIDENCE` | relevant files changed since the evidence was produced |
| `UNCOMMITTED_EVIDENCE` | evidence came from uncommitted code, so it can't be reproduced from any commit |
| `UNTRUSTED_PROVENANCE` | evidence was imported; the commit that produced it is unknown |
| `EVIDENCE_INTEGRITY` | a raw output no longer matches its recorded hash |
| `BAD_CRITERION`, `DANGLING_LINK`, `BROKEN_LINK`, `ORPHAN`, … | traceability defects |

Severity rises to **high** when the requirement traces to a hazard.

### Safety-case view

`groundcase safety-case` renders the safety-relevant part of the trace as a GSN-style
argument in Mermaid (GitHub draws it inline): hazards, the requirements that mitigate them,
derived requirements, and their evidence, each coloured by its computed status. Chapter 8 of the
[tutorial](https://github.com/udqu/groundcase/blob/main/examples/tutorial/TUTORIAL.md) builds one.

### Skills

| Skill | Finds |
|---|---|
| [verification-gaps](https://github.com/udqu/groundcase/blob/main/skills/verification-gaps/SKILL.md) | evidence that exists but doesn't support the requirement (scope, threshold, coverage, margin) |
| [requirements-audit](https://github.com/udqu/groundcase/blob/main/skills/requirements-audit/SKILL.md) | ambiguity, untestable wording, missing conditions, derivation gaps |
| [scenario-to-sim](https://github.com/udqu/groundcase/blob/main/skills/scenario-to-sim/SKILL.md) | runnable scenarios and acceptance criteria for unverified requirements |

Skills use the Agent Skills format (`SKILL.md`), and all their facts come from the
`groundcase` CLI, so they aren't tied to one agent vendor. They live in this repository's
[`skills/`](https://github.com/udqu/groundcase/tree/main/skills) folder, not in the PyPI package:
clone the repository (or copy the folder) and link it into your project, for example
`ln -s /path/to/groundcase/skills .claude/skills`. Findings follow
[docs/findings.md](https://github.com/udqu/groundcase/blob/main/docs/findings.md).

### Domain packs

[domains/uas/pack.toml](https://github.com/udqu/groundcase/blob/main/domains/uas/pack.toml) holds hazard categories, standards references
(SORA, ASTM F3269, UL 4600, DO-330) and scenario dimensions for small UAS;
[domains/ground-robot/pack.toml](https://github.com/udqu/groundcase/blob/main/domains/ground-robot/pack.toml) does the same for mobile ground
robots (ISO 3691-4, ANSI/RIA R15.08, ISO 13849, IEC 61508). Packs inform
skills. They don't change how the core computes gaps, and referencing a standard doesn't make
a case compliant with it.

## Guardrails on human records

- `groundcase decide` and `groundcase record` refuse to run without an interactive terminal.
- `.claude/settings.json` denies agents those two commands and direct writes to `decisions/` and `evidence/`.
- Each decision pins its assessment by sha256, recorded analyses and inspections hash their
  attachments, and `groundcase check` reports any edit made afterwards.

These are guardrails, not a security boundary. The real control is review of `decisions/` in
version control, ideally with signed commits.

## Roadmap

- Groundcase as the signal for a coding agent: pinned gate, mutation check, role permissions ([design note](https://github.com/udqu/groundcase/blob/main/docs/design/agent-loop.md)).
- More requirement adapters: ReqIF import (DOORS, Polarion), Doorstop, plain YAML.
- More test adapters: ctest/gtest and ROS 2 `launch_testing` through JUnit XML.
- Skills: `safety-review`, `release-readiness` (an evidence summary, never a go/no-go).
- Automotive domain pack (ISO 26262, ISO 21448, UL 4600) with a small example case.
- First PyPI release (the workflow is ready; see [docs/releasing.md](https://github.com/udqu/groundcase/blob/main/docs/releasing.md)).

## Licence

Apache License 2.0: see [LICENSE](https://github.com/udqu/groundcase/blob/main/LICENSE) and [NOTICE](https://github.com/udqu/groundcase/blob/main/NOTICE). Contributions are welcome; see [CONTRIBUTING.md](https://github.com/udqu/groundcase/blob/main/CONTRIBUTING.md).

## Development

```bash
.venv/bin/pytest -q     # builds a throwaway git repo per test as the system under assessment
```
