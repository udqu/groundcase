# Groundcase tutorial: stopbot

In about 90 minutes you take a small robot from "some requirements and some tests" to a
reproducible, evidence-backed assessment, and you see every Groundcase feature at least
once. Every command and every output below comes from a real run.

Terms in **bold** are defined in the [glossary](GLOSSARY.md).

**Contents**

0. [What Groundcase is](#0-what-groundcase-is)
1. [Set up](#1-set-up)
2. [Create a case](#2-create-a-case)
3. [The first trace](#3-the-first-trace)
4. [Link a test](#4-link-a-test)
5. [Gather evidence](#5-gather-evidence)
6. [Fix the failure, and watch evidence go stale](#6-fix-the-failure-and-watch-evidence-go-stale)
7. [Close the unmitigated hazard](#7-close-the-unmitigated-hazard)
8. [The safety-case view](#8-the-safety-case-view)
9. [Findings: what the engine cannot see](#9-findings-what-the-engine-cannot-see)
10. [Inspect, assess, check, decide](#10-inspect-assess-check-decide)
11. [Breaking things on purpose](#11-breaking-things-on-purpose)
12. [Agent skills](#12-agent-skills)
13. [Beyond the tutorial](#13-beyond-the-tutorial)

---

## 0. What Groundcase is

Autonomous systems are judged against **requirements**, and each requirement should be backed
by **evidence**: tests that pass, simulations that meet a threshold, analyses someone signed.
In practice that chain is kept in spreadsheets and people's heads, and it breaks quietly: a test
passed before the code changed, a requirement nobody tests, a hazard nobody addresses.

Groundcase keeps the chain in files and checks it with a tool:

```
 hazards ──mitigated by──▶ requirements ──verified by──▶ tests & simulation campaigns
                               │                                   │
                               │                          evidence records
                               │                   (pinned to a commit, hashed)
                               ▼                                   ▼
                        ┌──────────────── trace engine ────────────────┐
                        │  computes statuses and GAPS — no AI involved │
                        └──────────────────────┬───────────────────────┘
                                               ▼
               agent skills (optional) review what a machine can't, with checkable citations
                                               ▼
                       assessment (a frozen snapshot)  ──▶  human decision
```

Every link in the chain raises two kinds of question:

- **Mechanical:** does every hazard have a requirement, and every requirement a test? Did it pass,
  on the current code? The **trace engine** answers these exactly (chapters 3 to 8).
- **Judgement:** does this test actually show what the requirement says? A reviewer, a person or
  an AI agent, answers these as **findings** that must cite checkable things (chapters 9 and 12).

An **assessment** freezes both, and a person decides (chapter 10).

Three rules hold it together:

1. **Facts come from tools, judgement from people (and agents).** Whether a requirement is
   verified is computed, never generated.
2. **Every claim cites something checkable.** A finding pointing at a file, a line, a test or an
   evidence record is checked; one that cites nothing is rejected.
3. **Evidence knows what it ran on.** A pass recorded before the code changed no longer counts.

What it is **not**: a certification tool. It prepares evidence and finds gaps; an accountable
person decides.

---

## 1. Set up

You need Python 3.11+ and git. Install Groundcase once, then work on a **copy** of the tutorial
so you can redo it any time:

```bash
export GROUNDCASE=/path/to/groundcase          # where you cloned the repository
python -m venv $GROUNDCASE/.venv && $GROUNDCASE/.venv/bin/pip install -e "$GROUNDCASE[test]"
source $GROUNDCASE/.venv/bin/activate          # puts `groundcase` and `python` on your PATH

cp -r $GROUNDCASE/examples/tutorial ~/gc-tutorial
cd ~/gc-tutorial/stopbot
git init -q && git add . && git commit -qm "stopbot as delivered"
```

If `git commit` says it doesn't know who you are (a fresh git install), tell it once and repeat
the commit:

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

The robot is the **system** under assessment. It must be a git repository: that is how
Groundcase knows which version of the code a piece of evidence belongs to.

Meet stopbot. It drives at up to 1.5 m/s and brakes when an obstacle is within its computed
stopping distance ([controller.py](stopbot/stopbot/controller.py)). Its simulation
([sim.py](stopbot/stopbot/sim.py)) adds floor friction, sensor noise, sensor dropouts and people
stepping out from behind shelves.

```bash
python -m pytest -q
python -m stopbot.campaign --out /tmp/stopbot-results
```

```
......                                                                   [100%]
6 passed in 0.05s
dry-0.5      margin_min +0.346 m  collisions 0%  impact 0.00 m/s
...
wet-1.5      margin_min +0.043 m  collisions 0%  impact 0.00 m/s
...
```

The tests pass and nothing collides. Keep an eye on `wet-1.5`.

---

## 2. Create a case

> **Why this matters.** Assurance material (requirements, evidence, reviews, decisions) usually ends up
> scattered across spreadsheets, wikis and inboxes, and nobody can say which version of the code it
> refers to. A case keeps all of it in one folder, in git, next to the system it describes. Here you
> create one and tell it how to run stopbot's tests and simulation.

A **case** is the folder that holds everything Groundcase knows about one system: configuration,
requirements, evidence, findings, assessments and decisions. It lives *next to* the system, not
inside it.

```bash
cd ~/gc-tutorial
groundcase init case --system stopbot
cd case
```

```
wrote .../case/groundcase.toml
wrote .../case/requirements/example.sdoc
wrote .../case/.gitignore
wrote .../case/requirements/groundcase.sgra
```

Open `groundcase.toml` and make two edits:

1. stopbot keeps its code in `stopbot/`, not `src/`. Set `sources = ["stopbot"]`.
2. Tell Groundcase about the simulation **campaign**. Replace the commented `[campaigns.sim]`
   block with:

   ```toml
   [campaigns.stopbot]
   command = "python -m stopbot.campaign --out {out}"
   output = "campaign.json"
   estimate_minutes = 1
   ```

Then swap the example requirements for stopbot's:

```bash
rm requirements/example.sdoc
cp ../case-files/stopbot.sdoc requirements/
groundcase items
```

```
HZ-1       HAZARD      Hazardous   Collision with an obstacle
HZ-2       HAZARD      Major       Payload damage from harsh braking
HZ-3       HAZARD      Catastrophic Person stepping into the path
SR-1       REQUIREMENT System      Stop before obstacles
SR-2       REQUIREMENT System      Safe stop on sensor loss
SR-3       REQUIREMENT System      Gentle braking
SR-5       REQUIREMENT System      Speed limit
SS-1       REQUIREMENT Subsystem   Detect a silent sensor
SS-2       REQUIREMENT Subsystem   Brake at the stopping distance
```

(There is no SR-4 yet: you will write it in chapter 7.)

### Anatomy of a requirement

Requirements are written in [StrictDoc](https://strictdoc.readthedocs.io) format, plain text that
lives in git. Open `requirements/stopbot.sdoc` and look at SR-1:

```
[REQUIREMENT]
UID: SR-1                                   ← unique ID, used everywhere
TIER: System                                ← System or Subsystem
VERIFICATION: Test, Simulation              ← the methods that must show it
TITLE: Stop before obstacles
STATEMENT: >>>
On dry and wet floors, from any speed up to 1.5 m/s, the robot shall stop
at least 0.2 m before a static obstacle.
<<<
ACCEPTANCE: >>>                             ← machine-checkable conditions on campaign results
stopbot / dry-* / margin_min >= 0.2
stopbot / wet-* / margin_min >= 0.2
<<<
IMPLEMENTED_IN: >>>                         ← the code that implements it
stopbot/controller.py
<<<
RELATIONS:
- TYPE: Parent
  VALUE: HZ-1
  ROLE: Mitigates                           ← this requirement mitigates hazard HZ-1
```

An **acceptance criterion** reads `<campaign> / <row glob> / <metric> <op> <number>`: in the
results of campaign `stopbot`, every row whose name matches `wet-*` must have `margin_min >= 0.2`.

Other things to notice in the file:

- **Hazards** (`[HAZARD]`) have a severity. A requirement mitigates a hazard with
  `ROLE: Mitigates`.
- **Subsystem** requirements derive from system requirements with a plain `Parent` relation
  (SS-1 from SR-2, SS-2 from SR-1).
- SR-5 is verified by **Inspection**, a method no tool can check automatically.
- An optional `RATIONALE` says where a requirement or a threshold comes from. A convention worth
  adopting: write "Owner decision, <date>" when the accountable person chose the value.

StrictDoc validates the file before Groundcase reads it: a typo in a field name or a link to a
non-existent ID is reported with its line number.

---

## 3. The first trace

> **Why this matters.** The cheapest problems to fix are structural: a requirement with no
> test, a hazard no requirement addresses. In a real project with hundreds of items they are easy to
> miss by eye. The trace finds them in a second, without running anything, so it is the first thing
> to run on any case.

```bash
groundcase trace
```

```
# Traceability report: stopbot

- System commit: `d0ed82ed50`
- Requirements fingerprint: `58ce05b98403`
- Evidence used: none
- 6 requirements, 3 hazards, 3/6 tests linked to a requirement
- Status: ⬜ unverified 5, 📝 manual 1
- Gaps: 9 high, 0 medium, 0 low, 1 info

| | ID | Tier | Safety | Methods | Tests | Criteria | Title |
|---|---|---|---|---|---|---|---|
| ⬜ | SR-1 | System | ⚠ | T:not-run S:not-run | 1 | 0/2 | Stop before obstacles |
| ⬜ | SR-2 | System | ⚠ | T:not-run S:not-run | 1 | 0/1 | Safe stop on sensor loss |
| ⬜ | SR-3 | System | ⚠ | T:missing |  |  | Gentle braking |
| 📝 | SR-5 | System | ⚠ | I:manual |  |  | Speed limit |
| ⬜ | SS-1 | Subsystem | ⚠ | T:not-run | 1 |  | Detect a silent sensor |
| ⬜ | SS-2 | Subsystem | ⚠ | T:not-run | 1 |  | Brake at the stopping distance |

## Gaps
- **high** `NOT_RUN:SR-1`: 1 linked test(s) but no test-run evidence; run `groundcase verify`
- **high** `NOT_RUN:SR-1#2`: no evidence from campaign 'stopbot' for 'stopbot / dry-* / margin_min >= 0.2'; ...
- ...
- **high** `NO_TEST:SR-3`: VERIFICATION lists Test but no test is linked
- **high** `UNMITIGATED_HAZARD:HZ-3`: no requirement mitigates hazard HZ-3 (Catastrophic)
- **info** `MANUAL_EVIDENCE_REQUIRED:SR-5`: Inspection cannot be checked automatically; ...

## Tests not linked to any requirement (3)
- `tests/test_controller.py::test_cruise_speed_is_held_when_the_way_is_clear`
- ...
```

How to read it:

- **The header** says what was traced: the stopbot **commit** (your hash differs, since every
  git commit gets its own) and the requirements **fingerprint**, a hash of the requirement files.
  Both are recorded with every piece of evidence, so Groundcase can tell later whether the code or
  the requirements changed since.
- **Status** per requirement: ✅ verified, 🟡 weak, 🟠 partial, ❌ failing, ⬜ unverified,
  📝 manual. Each is defined in the glossary; you will meet all of them.
- **Methods**: the state of each verification method (`T` test, `S` simulation, `I` inspection):
  `pass`, `weak`, `fail`, `not-run`, `missing`, `manual`.
- **⚠ Safety**: the requirement traces up to a hazard. Gaps on safety-related requirements are
  rated **high**.
- A **gap** has an ID like `NOT_RUN:SR-1#2`: its code, its subject, and a number when the same
  code appears more than once for the subject. The IDs are stable, so findings can cite them.

Four kinds of gap so far:

| Gap | Meaning |
|---|---|
| `NOT_RUN` | Links exist, but no evidence has been gathered yet. Expected on day one. |
| `NO_TEST` | SR-3 says it is verified by test, but no test claims to verify it. |
| `UNMITIGATED_HAZARD` | HZ-3, a person stepping out, has no requirement addressing it. |
| `MANUAL_EVIDENCE_REQUIRED` | SR-5 needs a human inspection record; information only. |

To look at one requirement in detail:

```bash
groundcase show SR-1
```

This prints its statement, links, tests (with file and line), criteria, measured values and gaps
as JSON. It is what agent skills use, and handy for you too.

---

## 4. Link a test

> **Why this matters.** A passing test says nothing about a requirement unless it is linked to it.
> The link lives in the test itself, next to the code it checks, so it moves with the code instead of
> rotting in a separate spreadsheet. Here you write and link a test for SR-3, which the trace said had none.

Tests claim the requirements they verify with a marker. Open
`../stopbot/tests/test_controller.py`; you will see, for example:

```python
@pytest.mark.verifies("SR-2", "SS-1")
def test_a_silent_sensor_is_detected_as_a_fault():
```

Groundcase reads these markers by scanning the test files, without running anything. (The marker
also works on a test class, or for a whole module as `pytestmark = pytest.mark.verifies(...)`.
stopbot's `pytest.ini` registers the marker so pytest doesn't warn about it.)

Close `NO_TEST:SR-3` by adding a test at the end of `tests/test_controller.py`:

```python
@pytest.mark.verifies("SR-3")
def test_the_braking_command_never_exceeds_the_payload_limit():
    for floor in ("dry", "wet"):
        for speed in (0.5, 1.0, 1.5):
            r = run(Scenario(speed=speed, floor=floor), seed=1)
            assert r.max_decel_cmd <= 3.0
```

Commit it (Groundcase cares about commits; chapter 11 shows why):

```bash
cd ../stopbot && git commit -qam "Test the braking limit (SR-3)" && cd ../case
groundcase trace
```

`NO_TEST:SR-3` is gone; SR-3 is now `not-run` like the others.

---

## 5. Gather evidence

> **Why this matters.** "The tests passed" is only worth something if you can say which code
> they ran on. Groundcase runs the tests and the simulation itself and records each run as evidence:
> the commit, the results, and hashes of the raw outputs. Here the evidence shows something the
> passing tests never did: on a wet floor, stopbot stops much closer than SR-1 allows.

```bash
groundcase verify
```

```
running tests of stopbot in .../stopbot ...
recorded EV-20261222T054029Z-tests: 7 tests, 0 failed, exit 0, 0.7 s, commit a52acc905c
```

That ran stopbot's own test command and wrote an **evidence record** to
`evidence/EV-...-tests.json`. Open it: it holds the commit the tests ran on, any uncommitted files
(with their hashes), the requirements **fingerprint**, the exact command, the environment, every
test's outcome, and the raw JUnit output with its sha256.

```bash
groundcase trace
```

```
| 🟠 | SR-1 | System | ⚠ | T:pass S:not-run | 1 | 0/2 | Stop before obstacles |
| 🟠 | SR-2 | System | ⚠ | T:pass S:not-run | 1 | 0/1 | Safe stop on sensor loss |
| ✅ | SR-3 | System | ⚠ | T:pass | 1 |  | Gentle braking |
| ✅ | SS-1 | Subsystem | ⚠ | T:pass | 1 |  | Detect a silent sensor |
| ✅ | SS-2 | Subsystem | ⚠ | T:pass | 1 |  | Brake at the stopping distance |
```

🟠 **partial**: SR-1 and SR-2 have passing tests, but their simulation criteria haven't been
checked yet. Now the campaign:

```bash
groundcase campaign run stopbot
groundcase trace
```

```
- Status: ✅ verified 4, ❌ failing 1, 📝 manual 1
- **high** `FAILING:SR-1`: 'stopbot / wet-* / margin_min >= 0.2': 1/3 rows fail margin_min >= 0.2 (wet-1.5: 0.04297)
```

There it is. All tests pass, nothing collides, and still the robot fails a requirement: at
1.5 m/s on a wet floor it stops only **4 cm** short of the obstacle, not the required 20 cm. The
message names the row and the measured value.

**Why?** `ASSUMED_DECEL = 3.0` in `controller.py`: the controller assumes the floor can always
deliver 3 m/s² of braking. A wet floor (friction 0.15) gives only 1.47 m/s².

---

## 6. Fix the failure, and watch evidence go stale

> **Why this matters.** In real projects, last month's results get
> quoted as if they still applied. A fix only counts once there is fresh evidence for the fixed code.
> Here you fix the bug, watch the old evidence stop counting the moment the code changes, and re-run.

Change the assumption to the worst floor the robot operates on. In
`../stopbot/stopbot/controller.py`:

```python
ASSUMED_DECEL = 1.4       # m/s^2, worst floor we operate on (wet: 0.15 g)
```

Don't commit yet. Trace again:

```
- Status: 🟡 weak 4, ❌ failing 1, 📝 manual 1
- **high** `FAILING:SR-1`: ... (wet-1.5: 0.04297)
- **high** `STALE_EVIDENCE:SR-1`: tests passed in EV-...-tests, but changed since it ran: stopbot/controller.py
- **high** `STALE_EVIDENCE:SR-1#2`: 'stopbot / dry-* / margin_min >= 0.2' passed in EV-...-campaign-stopbot, but changed since it ran: stopbot/controller.py
- ...
```

Every pass that involved `controller.py` is now 🟡 **weak**: the evidence is real, but it
describes code that no longer exists. And the failure is still reported, because nothing has
shown the fix works yet. Groundcase decides what is affected using each requirement's
`IMPLEMENTED_IN` and its tests' files; a campaign exercises the whole system, so any change under
`sources` makes campaign evidence stale.

Commit, then gather fresh evidence:

```bash
cd ../stopbot && git commit -qam "Assume the worst floor when computing the stopping distance (SR-1)" && cd ../case
groundcase verify
groundcase campaign run stopbot
groundcase trace
```

```
- Status: ✅ verified 5, 📝 manual 1
- **high** `UNMITIGATED_HAZARD:HZ-3`: no requirement mitigates hazard HZ-3 (Catastrophic)
- **info** `MANUAL_EVIDENCE_REQUIRED:SR-5`: ...
```

`groundcase show SR-1` now reports both criteria at `3/3 rows pass`; the wet floor at 1.5 m/s
stops 0.46 m short.

---

## 7. Close the unmitigated hazard

> **Why this matters.** A hazard with no requirement addressing it has nothing in
> the evidence arguing that it is handled. The trace flagged HZ-3 in chapter 3. Here you write the
> missing requirement, and Groundcase checks it against simulation results you already have.

HZ-3 is a person stepping out from behind a shelf. The campaign already has scenarios for it
(`popup-dry`, `popup-wet`: a person appears 0.8 m ahead of the robot at 1.5 m/s). Add a
requirement to `requirements/stopbot.sdoc`, just before SR-5:

```
[REQUIREMENT]
UID: SR-4
TIER: System
VERIFICATION: Simulation
TITLE: Do not hit a person who steps out
STATEMENT: >>>
On dry and wet floors, at 1.5 m/s, the robot shall not hit a person who steps into its path 0.8 m or more ahead.
<<<
ACCEPTANCE: >>>
stopbot / popup-* / collisions == 0
<<<
IMPLEMENTED_IN: >>>
stopbot/controller.py
<<<
RELATIONS:
- TYPE: Parent
  VALUE: HZ-3
  ROLE: Mitigates
```

```bash
groundcase trace
```

```
- Status: ✅ verified 6, 📝 manual 1
- Gaps: 0 high, 0 medium, 0 low, 1 info
```

Notice you did not re-run anything. A new requirement is checked against the **existing**
evidence, which is still valid because the code hasn't changed.

**But is it enough?** Look at the numbers: the evidence file shows `popup-wet` with
`margin_min` 0.043: the robot stops **4 cm** from a person on a wet floor. The requirement
passes as written. Whether 4 cm is acceptable is not something a tool should decide. It is the
kind of question the assessment and the human decision (chapter 10) exist for, and the place
where a reviewer might ask for a lower speed near shelves.

---

## 8. The safety-case view

> **Why this matters.** Reviewers and certifiers don't read trace tables; they want the
> argument: these are the hazards, this is how each is handled, this is the evidence. The safety-case
> view draws that argument from the same data as the trace, so the picture can't disagree with the
> facts.

```bash
groundcase safety-case --out safety-case.md
```

This draws the safety argument as a diagram (Mermaid, which GitHub and many editors render):
a top claim, then every hazard, the requirements that mitigate it, the requirements derived
from those, and a bubble with each one's evidence, all coloured by computed status. The claim at
the top is labelled *under review, not a conclusion*. Requirements that trace to no hazard are
left out, since they are not part of the safety argument.

Open `safety-case.md` in an editor with a Markdown preview (or push it to GitHub) to see it.

---

## 9. Findings: what the engine cannot see

> **Why this matters.** Some questions a tool can answer exactly: does a test exist, did it pass,
> on the current code? Others need a reviewer: does this test actually show what the requirement
> says? The trace engine answers only the first kind. A **finding** records the second kind, a
> reviewer's judgement (yours or an agent's), in a form that can be checked: it must cite real
> files, lines, tests or evidence, and `groundcase findings validate` rejects any citation that
> doesn't resolve. Findings don't change statuses; they sit beside them, like a code review next to
> CI results.

Here is one the engine can't see: SR-2 is ✅ verified, but its test doesn't check
what SR-2 requires. You will record that in five steps.

**Step 1: look at the test linked to SR-2.**

```bash
grep -n "def test_a_silent_sensor" -A 7 ../stopbot/tests/test_controller.py
```

```
25:def test_a_silent_sensor_is_detected_as_a_fault():
26-    ctl = BrakeController()
27-    t = 0.0
28-    while not ctl.step(None, 1.0, 0.01).fault:
29-        t += 0.01
30-        assert t < 1.0
31-    assert t <= SENSOR_TIMEOUT + 0.02
```

It checks that a silent sensor raises the **fault flag** within 0.2 s. SR-2 requires the robot to
**stop** without hitting anything. The test never checks the stop (the campaign does, which is why
SR-2 is still verified). That gap between what is claimed and what is shown is a **finding**.

**Step 2: write the finding.** Findings are JSON files in the case's `findings/` folder. This
command creates the folder and the file (paste it whole):

```bash
mkdir -p findings
cat > findings/my-review.json <<'EOF'
{
  "schema": "groundcase/findings/v1",
  "produced_by": {"skill": "manual-review", "skill_version": "1", "model": "human"},
  "scope": "SR-2 and its test.",
  "findings": [
    {
      "id": "F-001",
      "title": "SR-2's test checks the fault flag, not the stop",
      "severity": "medium",
      "category": "weak-verification",
      "claim": "The only test linked to SR-2 checks that a silent sensor raises the fault flag in time, but never checks that the robot then stops, which is what SR-2 requires.",
      "subjects": ["SR-2"],
      "evidence": [
        {"type": "file", "ref": "tests/test_controller.py:28", "quote": "while not ctl.step(None, 1.0, 0.01).fault:"},
        {"type": "item", "ref": "SR-2"}
      ],
      "recommendation": "Add a test that simulates a sensor dropout and asserts the robot stops short of the obstacle.",
      "challenge": {"status": "survived", "note": "The dropout campaign does check collisions, so SR-2 is covered by simulation; the finding is about the test alone."}
    }
  ]
}
EOF
```

**Step 3: read what the finding points at.** The `evidence` list is what makes it checkable:

- `"ref": "tests/test_controller.py:28"` points at **line 28** of the test file, the `while` line
  in step 1's output. Paths are relative to the system (stopbot).
- `"quote"` is the text that must appear on that line. It pins the citation to the code, not just
  to a line number (step 4 shows why).
- `{"type": "item", "ref": "SR-2"}` points at the requirement.

You don't need to change anything: line 28 is right for an unmodified copy. (If you edited the
test file, use the line number step 1 printed for the `while` line.) The other fields: `claim` is
one statement that could be proven wrong; `challenge` records your attempt to prove it wrong
before keeping it.

**Step 4: validate it.**

```bash
groundcase findings validate findings/my-review.json
```

```
OK: 1 finding(s), every citation resolves
```

The validator checked that SR-2 exists, that the file exists, that line 28 exists, and that the
**quote** actually appears on it. Every finding must cite at least one file, test, evidence record
or gap; one citing only requirement IDs is rejected as an opinion.

**Step 5: see why the quote matters.** Add a line at the top of the test file, which shifts
every line down by one, and validate again:

```bash
sed -i '1i # a comment that shifts every line' ../stopbot/tests/test_controller.py
groundcase findings validate findings/my-review.json
```

```
REJECTED: 1 problem(s)
  - F-001: quote 'while not ctl.step(None, 1.0, 0.01).fault:' not found at tests/test_controller.py:28; it appears at line 29
```

Without the quote, the citation would silently point at the wrong line. Undo the edit:

```bash
(cd ../stopbot && git checkout tests/test_controller.py)
```

**Optional: citing files outside the system.** Findings can cite only files in the system and the
case, unless you add more places to look. To let them cite the ground-robot **domain pack** (its
hazard categories and standards), add this at the end of `groundcase.toml`:

```toml
[citations]
extra_roots = ["/workspace/groundcase"]      # where Groundcase is ($GROUNDCASE)
```

After that, a citation such as `{"type": "file", "ref": "domains/ground-robot/pack.toml", "quote": "appearing suddenly"}`
resolves. Set `domain = "ground-robot"` at the top of `groundcase.toml` so skills know which pack
applies.

---

## 10. Inspect, assess, check, decide

> **Why this matters.** A decision ("stopbot may run in the warehouse") must say exactly
> what it was based on, or nobody can tell later whether it still holds. An assessment freezes that
> basis: commit, requirements, evidence by hash, gaps, findings and assumptions. A person then records
> a decision against it, and Groundcase makes sure only a person can. First, though, SR-5 is still
owed something only a person can do: an inspection.

**Inspect SR-5.** Since chapter 3, SR-5 (the speed limit) has shown 📝 and an info reminder: it is
verified by **Inspection**. An inspection is evidence like any other: it records what was checked,
by whom, on which commit, with the report attached and hashed, and it goes stale when the code (or
the requirement's wording) changes. SR-5 names `stopbot/controller.py`. Is the limit enforced there?

```bash
grep -rn "CRUISE_SPEED" ../stopbot/stopbot/
```

```
../stopbot/stopbot/controller.py:11:CRUISE_SPEED = 1.5        # m/s, the fastest the robot is allowed to drive
```

Defined, never used: nothing stops the robot driving faster. Write the report and record it:

```bash
cat > inspection-sr5.md <<'EOF'
# Inspection of SR-5 (speed limit), stopbot
Checked: stopbot/controller.py and every use of CRUISE_SPEED.
Found: CRUISE_SPEED (1.5 m/s) is defined but never used; nothing limits speed.
Result: not met.
EOF
groundcase record SR-5 --file inspection-sr5.md
```

It shows SR-5's statement and asks for your name, your role, the outcome and a summary. Answer
`fail`, with a summary such as *CRUISE_SPEED is defined but never used; nothing limits speed.*
Like `decide`, it refuses to run from a script or an agent.

```bash
groundcase trace
```

```
- Status: ✅ verified 6, ❌ failing 1
...
- **high** `FAILING:SR-5`: the inspection recorded by <you> in EV-...-inspection-SR-5 found the requirement not met: CRUISE_SPEED is defined but never used; nothing limits speed.
```

The reminder became a verdict. **Fix it**: in `../stopbot/stopbot/controller.py`, in `step()`, add
the two marked lines right after the fault handling:

```python
        if self.fault:                                 # blind: stop and stay stopped
            return Command(BRAKE_DECEL if speed > 0 else 0.0, True, True)
        if speed > CRUISE_SPEED:                       # SR-5: never faster than the limit   ← add
            return Command(BRAKE_DECEL, True, False)                                      # ← add
```

The controller changed, so every piece of evidence is stale. Commit, re-run, inspect again:

```bash
cd ../stopbot && git commit -qam "Enforce the speed limit (SR-5)" && cd ../case
groundcase verify
groundcase campaign run stopbot
cat > inspection-sr5.md <<'EOF'
# Inspection of SR-5 (speed limit), stopbot
Checked: stopbot/controller.py, BrakeController.step.
Found: above CRUISE_SPEED (1.5 m/s) the controller commands full braking.
Result: met.
EOF
groundcase record SR-5 --file inspection-sr5.md      # answer pass this time
groundcase trace
```

```
- Status: ✅ verified 7
- Gaps: 0 high, 0 medium, 0 low, 0 info
```

Every requirement verified, nothing left to remind you of. The failed inspection stays in
`evidence/` as history; the newest record per requirement and method is the one that counts.

**Assess.** An **assessment** freezes everything a reviewer needs into one record:

```bash
groundcase assess --findings findings/my-review.json --title "stopbot tutorial review" \
                  --assume "Floors are dry or wet; no ice."
```

```
wrote .../assessments/AS-20261222T054112Z.json and .../assessments/AS-20261222T054112Z.md
```

Open the `.md`: the system commit, the requirements fingerprint, every piece of evidence used
(by hash), the statuses, every gap, your findings with who or what produced them, your
assumptions, and the standing disclaimer that this is not an approval. Anyone can re-derive it
from the same commit.

`groundcase check` verifies integrity across the case: raw evidence still matches its hashes,
assessments still match the evidence they used, decisions still match their assessments.

```
integrity OK
```

Now the **decision**. Only a person records one, from an interactive terminal:

```bash
groundcase decide AS-20261222T054112Z         # use your assessment's ID
```

It asks for your name, role, a decision (`accept`, `accept-with-conditions`, `reject`, `defer`),
any conditions, and a required rationale. Try, for example, *accept-with-conditions: speed limited
near shelves until the SR-4 margin on wet floors is improved*. The decision goes to `decisions/`,
pinned to the assessment by hash.

From a script or an agent it refuses:

```
groundcase: decisions are recorded only from an interactive terminal, by the accountable engineer; agents and scripts cannot record them
```

Edit the assessment afterwards and `check` notices:

```bash
sed -i 's/stopbot tutorial review/stopbot tutorial review (edited)/' assessments/AS-*.json
groundcase check
```

```
  - D-...: assessment AS-... was modified after the decision
1 integrity problem(s)
```

Undo the edit (this removes the " (edited)" text again) and check once more:

```bash
sed -i 's/ (edited)//' assessments/AS-*.json
groundcase check
```

```
integrity OK
```

Be clear about what this is: a **guardrail**,
not a security boundary. Someone determined can fake a terminal or rewrite the files; the real
control is reviewing `decisions/` in version control, ideally with signed commits.

---

## 11. Breaking things on purpose

> **Why this matters.** Every gap type turns up in a real project sooner or later: a
> typo in a link, a deleted test, a hand-edited result file. Triggering each one on purpose teaches
> you to recognise it and shows that the trace catches it. Try two or three; the rest are reference.

Each exercise below is a small edit that triggers one gap. Make the edit, run
`groundcase trace`, read the message, then undo the edit. (Requirement edits are in
`requirements/stopbot.sdoc`; test edits in `../stopbot/tests/test_controller.py`.)

| # | Edit | Gap you get | What it means |
|---|---|---|---|
| 1 | Add `@pytest.mark.verifies("SR-99")` above `def test_cruise_speed_is_held...` | `DANGLING_LINK` | A test claims a requirement that doesn't exist (typo, or a deleted requirement). |
| 2 | Same, with `"HZ-1"` | `WRONG_LINK_TARGET` | Tests verify requirements; requirements mitigate hazards. |
| 3 | In SS-1, change `IMPLEMENTED_IN` to `stopbot/controler.py` | `BROKEN_LINK` | The code a requirement points at doesn't exist, so staleness can't be judged. |
| 4 | Delete SS-1's `RELATIONS` block | `ORPHAN` | A subsystem requirement that derives from nothing: why does it exist? |
| 5 | Add a second relation to SS-1: `- TYPE: Parent` / `VALUE: HZ-1` (no role) | `WRONG_RELATION` | A hazard is mitigated (`ROLE: Mitigates`), not derived from. |
| 6 | In SR-3, add `ACCEPTANCE: >>>` / `stopbot / * / decel_cmd_max <= 3.0` / `<<<` after its statement | `METHOD_UNDECLARED` | Criteria given, but `VERIFICATION` doesn't list Simulation. |
| 7 | Instead, change SR-3 to `VERIFICATION: Test, Simulation` | `NO_ACCEPTANCE_CRITERIA` | Claims simulation, but states nothing measurable. |
| 8 | In SR-1's `ACCEPTANCE` (in `requirements/stopbot.sdoc`), change `wet-*` to `icy-*` | `BAD_CRITERION` | A criterion matching no rows is an error, never a pass. |
| 9 | Delete SS-2's `IMPLEMENTED_IN` block | `NO_IMPLEMENTATION_LINK` (info) | Without it, any source change makes SS-2's evidence stale. |
| 10 | Edit a comment in `controller.py`, then `groundcase verify` **without committing** | `UNCOMMITTED_EVIDENCE` (and 🟡) | The pass belongs to code that isn't in any commit, so nobody can reproduce it. Undo with `git checkout`, then `verify` again. |
| 11 | `python -m stopbot.campaign --out /tmp/manual` in `../stopbot`, then `groundcase campaign import stopbot /tmp/manual/campaign.json --note "run by hand"` | `UNTRUSTED_PROVENANCE` | Results produced outside Groundcase: the producing commit is unknown. Run `groundcase campaign run stopbot` to supersede them. |
| 12 | Copy `evidence/raw/EV-...-tests/junit.xml` somewhere safe, append a line to it, run `trace` and `check` | `EVIDENCE_INTEGRITY` | Raw evidence no longer matches its recorded hash, so it is not used. Copy the original back. |

Exercise 10 also shows `STALE_EVIDENCE` on the campaign (its code changed), and every status 🟡.
After all twelve, `groundcase trace` should be back to "verified 7".

You have now seen every gap code Groundcase has.

---

## 12. Agent skills

> **Why this matters.** Judgement work (reviewing requirements, checking that tests show what they
> claim) is slow, and an AI agent can do a useful first pass. The risk is an agent that sounds sure
> and makes things up. Skills make the agent take every fact from Groundcase, and its findings go
> through the same validator as yours, so an invented citation is rejected.

Skills are instructions for an AI agent (Claude Code here). Make the skills available in your tutorial folder and start Claude Code there:

```bash
mkdir -p ~/gc-tutorial/.claude && ln -s $GROUNDCASE/skills ~/gc-tutorial/.claude/skills
cd ~/gc-tutorial && claude
```

Then ask, for example:

- *"Which stopbot requirements aren't adequately verified?"* → **verification-gaps**. It should
  find what you found in chapter 9, and probably more.
- *"Audit the stopbot requirements."* → **requirements-audit**: ambiguity, missing conditions,
  untestable wording, hazards from the domain pack that the case lacks.
- *"Propose simulation scenarios for SR-4."* → **scenario-to-sim**: runnable scenarios and
  acceptance criteria, within what the simulator can express.

The first two write a findings file (run `groundcase findings validate` on it, and include it
in an assessment with `groundcase assess --findings ...`); scenario-to-sim writes a proposal to
`proposals/` for you to apply or not. A skill never edits requirements or records decisions. Type
`/exit` to leave Claude Code.

**What to expect.** An agent's wording varies from run to run, but on stopbot the three skills
tend to converge on the same weak spot from different sides:

- verification-gaps: SR-4 passes on a wet floor by only about 4 cm, and the margin depends on a
  friction value nobody confirmed.
- requirements-audit: SR-4 cannot be met as written. Stopping from 1.5 m/s on a wet floor takes
  0.77 m, plus 0.15 m for the 0.1 s reaction the controller allows: more than the 0.8 m promised.
  It passes only because the simulator applies brake commands instantly.
- scenario-to-sim: the simulator cannot model that delay, and should.

That is the lesson of this chapter: **✅ verified means the evidence chain is complete and
current, not that the evidence is realistic.** The engine guarantees the first; judgement,
recorded as findings, is how you get at the second.

**Optional: make the hidden assumption visible.** Give the simulator the 0.1 s reaction delay,
commit, and re-run the campaign:

```bash
cd ~/gc-tutorial/stopbot
git apply <<'PATCH'
diff --git a/stopbot/sim.py b/stopbot/sim.py
index 413ea38..2c5f23e 100644
--- a/stopbot/sim.py
+++ b/stopbot/sim.py
@@ -7,6 +7,7 @@ Deterministic for a given seed.
 from __future__ import annotations
 
 import random
+from collections import deque
 from dataclasses import dataclass, field
 
 from .controller import BrakeController
@@ -24,6 +25,7 @@ class Scenario:
     noise: float = 0.02                   # range sensor noise, 1 sigma, m
     dropout_at: float | None = None       # sensor dies when the obstacle is this close, m
     popup_at: float | None = None         # obstacle invisible until this close, m
+    latency: float = 0.1                  # s from command to braking (SS-2 allows 0.1 s)
     dt: float = 0.01
     duration: float = 10.0
 
@@ -45,6 +47,7 @@ def run(sc: Scenario, seed: int = 0) -> Result:
     max_cmd, t = 0.0, 0.0
     trace = []
     sensor_dead = False
+    pending = deque([0.0] * round(sc.latency / sc.dt))   # commands still in flight
     while t < sc.duration:
         gap = sc.obstacle_at - x
         if gap <= 0:
@@ -60,7 +63,8 @@ def run(sc: Scenario, seed: int = 0) -> Result:
             reading = gap + rng.gauss(0.0, sc.noise)
         cmd = ctl.step(reading, v, sc.dt)
         max_cmd = max(max_cmd, cmd.decel)
-        a = min(cmd.decel, floor_decel)                  # the floor caps real braking
+        pending.append(cmd.decel)
+        a = min(pending.popleft(), floor_decel)          # late, and capped by the floor
         v = max(v - a * sc.dt, 0.0)
         x += v * sc.dt
         t += sc.dt
PATCH
git commit -qam "Model the 0.1 s reaction delay in the simulator"
cd ../case
groundcase campaign run stopbot
groundcase trace
```

```
- Status: ✅ verified 6, ❌ failing 1
...
| ❌ | SR-4 | System | ⚠ | S:fail |  | 0/1 | Do not hit a person who steps out |
...
- **high** `FAILING:SR-4`: 'stopbot / popup-* / collisions == 0': 1/2 rows fail collisions == 0 (popup-wet: 1)
```

The same requirement, the same controller; only the model got more honest, and SR-4 fails.
Fixing it is a requirements decision (a longer pop-up distance, or a lower speed near shelves),
not a code change. Undo with `(cd ../stopbot && git revert --no-edit HEAD)` and re-run the campaign.

---

## 13. Beyond the tutorial

- **CI gate.** `groundcase trace --fail-on high` prints the same report, but its **exit code**
  (the number CI looks at: 0 passes, anything else fails) is 1 if any gap is at least that severe:

  ```bash
  groundcase trace --fail-on high > /dev/null; echo "exit code: $?"     # exit code: 0
  groundcase trace --fail-on info > /dev/null; echo "exit code: $?"     # exit code: 0
  ```

  The finished case has no gaps at all, so both pass. Repeat any exercise from chapter 11 and
  see which levels fail (exercise 9, an info gap, fails only `--fail-on info`).

  In GitHub Actions, the Groundcase action does this for you and puts the report on the run's
  page (see the README).
- **Machine-readable output.** `groundcase trace --json` gives the full graph for dashboards or
  your own checks.
- **StrictDoc's own tools** still work on the requirements:
  `strictdoc export --formats html requirements` builds a browsable site; `reqif-sdoc` exports to
  DOORS or Polarion.
- **Campaign management.** `groundcase campaign list` shows the configured campaigns.
  `groundcase grammar <folder>` copies the requirements grammar into a new folder.
- **Your own system**: `groundcase init <case> --system <repo>`, add `verifies` markers to your
  tests, write requirements, configure your test command and campaigns. Design campaign result
  rows around the conditions your requirements name, so a criterion can target exactly those rows.

Terms used in this tutorial are collected in the [glossary](GLOSSARY.md).
