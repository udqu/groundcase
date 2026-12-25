# Design note: Groundcase as the signal for a coding agent

Status: proposed for v0.2. Not built.

## The idea

Use the trace as the fitness signal for an agent that writes a system's code and tests:

```
human: requirements + acceptance criteria (fixed)
          ▼
builder agent: edits code and tests ──▶ groundcase verify / campaign run ──▶ groundcase trace --json
          ▲                                                                       │
          └──────────────────── gaps: what is still wrong ◀───────────────────────┘
stop when the gate passes  →  a human assesses and decides
```

Gaps are precise, machine-readable feedback tied to requirements (`NO_TEST:SR-3`,
`FAILING:SR-1#2` with the failing rows and values), which is better than "make the tests pass".

## The problem: the agent optimises the signal

Under pressure an agent takes the cheapest route to zero gaps. Each route needs a counter:

| Cheap route | Counter | State |
|---|---|---|
| Fake or edit evidence | Evidence is produced by Groundcase, hashed, pinned to the commit; `check` detects edits | built |
| Weaken a requirement or criterion | Requirements fingerprint; the gate pins it (below); the builder can't write `requirements/` | fingerprint built; pin and permissions not |
| Tests that link but check nothing | A reviewer agent's findings; mutation check (below) | reviewer built; mutation not |
| Make the simulator easier | Treat the simulator as part of the requirements basis: protected, and fingerprinted with them | not built |
| Approve its own work | Decisions are human-only | built |

The stopbot tutorial shows why the simulator row matters: SR-4 is ✅ only because the simulator
applies brake commands instantly (tutorial chapter 12). A builder agent searching for the
cheapest pass will find exactly such gaps.

## What to build

1. **Pinned gate.** `groundcase trace --fail-on high --expect-fingerprint <hash>` fails if the
   requirements changed. Extend the fingerprint to optional `[basis] paths` in `groundcase.toml`
   (the simulator, its parameter tables), so changing them counts as changing the requirements.
2. **Mutation check.** `groundcase mutate [REQ...]`: apply small faults to each requirement's
   `IMPLEMENTED_IN` code (flip a comparison, change a constant, drop a branch), re-run the linked
   tests and campaigns, and report a new gap `TESTS_DID_NOT_NOTICE` for any requirement whose
   evidence still passes. The mechanical form of "a test that can't fail is not evidence".
3. **Role permissions.** A Claude Code settings template for the builder: write access to the
   system's sources and tests only; no `requirements/`, `evidence/`, basis paths or `decisions/`.
4. **Findings as gaps.** An option for the gate to count surviving high-severity findings from a
   reviewer agent's findings file as blocking, so judgement feeds the loop too.
5. **A `build-to-requirements` skill** that runs the loop, plus a demo on stopbot: remove the
   speed limit's implementation (SR-5), let the agent close the gap under the pinned gate.

## Order

1 and 3 are small and remove the most dangerous routes. 2 is the novel piece and the most work.
4 and 5 compose the rest.
