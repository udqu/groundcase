---
name: verification-gaps
description: Find requirements whose verification is missing, failing, stale or weaker than the requirement claims, in a Groundcase case. Use when asked which requirements are not adequately verified, whether the evidence supports a requirement, or to review test and simulation coverage against requirements.
---

# Verification gaps

You review whether the evidence in a Groundcase case actually supports its requirements.
The trace engine has already computed the *mechanical* gaps (no test, not run, failing,
stale, untrusted). Your job is the part a machine cannot do: deciding whether evidence
that exists really verifies what the requirement says.

You prepare findings for an accountable engineer. You never conclude that a system is
safe, verified or ready to release, and you never edit requirements, tests, evidence or
decisions.

## Steps

1. **Get the facts.** From the case folder (the one holding `groundcase.toml`):
   ```bash
   groundcase trace --json --out /tmp/trace.json   # full graph, statuses, gaps
   groundcase trace --all                         # the same, readable
   ```
   Record the system commit and the evidence IDs from the output. They become part of your scope.

2. **Pick what to examine.** Look at every requirement with status `verified`, `weak` or `partial`,
   starting with the safety-related ones (⚠). For mechanical gaps, explain them only when you
   add something the engine didn't already say (a cause, a consequence, a fix).

3. **For each requirement, compare claim and evidence.** Run `groundcase show <UID>`, then read
   the requirement statement, every linked test (open the file at the line given), and every
   acceptance criterion with its measured values. Ask:
   - **Scope:** does the test exercise the conditions the statement names (mode, range band,
     distractors, closed loop vs. perfect inputs)? A test of a control law on perfect sensor
     data does not verify a requirement about operating on real sensors.
   - **Threshold:** does the test assert the requirement's number, or something weaker
     ("better than standing still" is not "within 3 m")?
   - **Coverage:** do the criterion rows cover the statement's whole range, and only that range?
   - **Margin:** does a passing value sit so close to its threshold that noise across seeds could flip it?
   - **Dependency:** does the evidence rest on something unverified, such as the simulator itself?
   - **Recorded analyses and inspections:** read the attached report in `evidence/raw/<EV-id>/`.
     Does it examine what the statement says, on the code the requirement names? You never
     record one yourself: `groundcase record` is for the person who did the work.

4. **Write findings** to `findings/<skill>-<date>.json` in the case folder, following
   `docs/findings.md`. Each finding states one falsifiable claim and cites what it rests on:
   `file` with line ranges for test code, `test` node IDs, `evidence` IDs, and `gap` IDs.
   Give every `file` citation into code a `quote`: a short, distinctive fragment of the
   cited lines. Validation then fails, and says where the text went, if the code has moved.

5. **Challenge every finding before you keep it.** Switch roles: try to show the finding
   wrong. Is there another test you missed (search the test tree for the behaviour, not
   just the marker)? Does the criterion actually cover the case? Is the threshold your
   own invention rather than the requirement's? Drop findings that don't survive. Mark
   the rest `survived` or `revised`, with one sentence saying what you checked.

6. **Validate:** `groundcase findings validate findings/<file>.json`. Fix every rejected
   citation. Never delete a citation just to pass validation unless the claim still stands without it.

7. **Report** in at most ten lines: how many requirements you examined, the findings by
   severity, and the two or three that matter most. Offer to freeze them with
   `groundcase assess --findings findings/<file>.json`.

## Severity

- **high**: a safety-related requirement (⚠) whose evidence does not support it, or any failing evidence.
- **medium**: evidence exists but is weaker than the claim, or the margin is thin.
- **low**: wording or traceability hygiene that could mislead a reviewer.
- **info**: an observation with no action needed.
