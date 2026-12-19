---
name: scenario-to-sim
description: Turn requirements that lack adequate simulation evidence into runnable simulation scenarios and measurable acceptance criteria for a Groundcase case. Use when asked to generate scenarios, edge cases or a simulation campaign for requirements, or to close simulation gaps.
---

# Scenario to simulation

You close the loop **requirement → scenario → simulation run → evidence**. The output is not
prose. It is a set of scenarios the system's own simulator can run, plus ACCEPTANCE criteria
that Groundcase can check against the results.

You propose; the engineer decides. Write proposals to a file. Don't edit requirements or
the simulator unless the user asks you to apply a specific proposal.

## Steps

1. **Find the targets.** From the case folder, run `groundcase trace --json --out /tmp/trace.json` and select:
   - requirements with `NO_ACCEPTANCE_CRITERIA`, `BAD_CRITERION` or `NOT_RUN` on Simulation;
   - safety-related requirements whose criteria pass with a thin margin, or whose criterion rows
     don't span the conditions the statement names (use the verification-gaps skill's findings if present).

2. **Learn what the simulator can do.** Read the campaign commands in `groundcase.toml`, then the
   simulator's own configuration surface (for drone_track: `SCENARIOS` in `src/drone_track/evaluate.py`,
   `SimConfig`, and `drone-sim --help`). List the parameters you can vary and their valid ranges.
   Never propose a scenario the simulator cannot express. Where it can't, write that down as a
   simulator capability gap.

3. **Derive scenarios from the statement, not from imagination.** For each requirement:
   - Name the conditions in the statement (mode, range band, speed, environment, distractors).
   - Cover the nominal case, every boundary of each condition, and the combinations the hazard
     analysis cares about. If the case declares a `domain`, use its pack's `scenario_dimensions`.
   - Give a seed count large enough for the margin you need to show. Say why.

4. **Write the proposal** to `proposals/scenarios-<date>.md` in the case folder. For each requirement, include:
   - the scenarios as runnable configurations (code for the simulator's scenario table, or CLI lines);
   - the ACCEPTANCE lines to add, in Groundcase syntax
     `<campaign> / <row glob> / <metric> <op> <number>`, using metrics the campaign already
     outputs (or the metric to add, stated as a simulator change);
   - a new `[campaigns.<name>]` block for `groundcase.toml` if a campaign is needed;
   - an estimate of runtime.

5. **Challenge** each proposal: does passing it actually show the requirement, or only something
   near it? Would it fail if the requirement were violated? A scenario that can't fail is not evidence.

6. **Report** the proposals briefly and ask which to apply. Once applied, the engineer (or you,
   if asked) runs `groundcase campaign run <name>` and `groundcase trace` to see the gap close or turn into a real failure.
