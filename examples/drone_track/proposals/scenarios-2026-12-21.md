# Simulation scenario proposals: drone_track, 2026-12-21

Produced by the scenario-to-sim skill (v0.1.0, claude-opus-5-5) from the trace at drone_track
`941c37f` and the findings `verification-gaps-2026-12-21.json` and `requirements-audit-2026-12-21.json`.
**Proposals only.** Nothing here has been applied to the requirements, the simulator or `groundcase.toml`.

Throughput reference: the loop campaign flies about 7 closed-loop flights (20 s each) per minute on 8 cores.

## Simulator capability gaps found

| Gap | Needed for | Size of change |
|---|---|---|
| G1. `drone-eval loop` cannot run a single mode (`--modes`) | P1, P3: extra seeds cost 4x without it | small: one CLI flag, filter `MODES` |
| G2. Loop results are pooled across scenarios (one row per mode) | criteria per scenario (e.g. separation against fast intruders only) | small: optional `--per-scenario` rows `"<mode> (<vision/oracle>) <scenario>"` |
| G3. No camera dropout / occlusion | P4 (audit F-004: bound on flight on prediction) | medium: `SimConfig.dropout=(t0, t1)` blanks frames; new metric |
| G4. Target size cannot differ from the size the estimator assumes | P5 (SYS-06 residual: range read long) | small: `SimConfig.target_span_scale` scaling the rendered drone |
| G5. No containment / minimum-altitude behaviour in guidance | audit F-008 | a requirement and a guidance feature are needed before any scenario |

## P1. SYS-02 and SYS-03: show the approach margin with enough runs

**Why:** SYS-02 passes at 3.6 m against 3.0 m, and SYS-03's approach row has failed once this week
(a bird beside a close drone). Both rest on 12 vision flights.

**Conditions in the statements:** approach mode, flying on estimates, the evaluation scenarios.

**Scenarios:** the existing four loop scenarios (`baseline figure8 shaky birds`), 10 seeds each:
40 vision flights. With zero violations in 40 flights, the per-flight violation rate is below
7.5% at 95% confidence (rule of three). That is evidence of a margin, not a guarantee; say so in
the assessment.

```toml
[campaigns.loop-approach]
command = "/workspace/.venv/bin/drone-eval loop --modes approach --seeds 10 --out {out}"   # needs G1
output = "loop.json"
estimate_minutes = 12
```

ACCEPTANCE to add:
```
SYS-02:  loop-approach / approach (vision) / range_min >= 3.0
SYS-03:  loop-approach / approach (vision) / held >= 1.0
SYS-03:  loop-approach / approach (vision) / in_view >= 0.99
```

**Challenge:** would it fail if the requirement were violated? Yes: `range_min` is the minimum
over every flight, and `held` is the fraction of flights with no loss of 1 s or more. It would
have caught this week's regression (held 0.92).

## P2. Audit F-005: minimum distance in follow and orbit

**Why:** HAZ-01 (collision) is bounded only in approach mode.

**Scenarios:** none new; the existing `loop` campaign already reports `range_min` per mode
(follow 12.1 m, orbit 11.6 m on vision).

ACCEPTANCE to add, after SYS-02 is generalised as the audit recommends (8 m proposed for follow and orbit):
```
loop / follow (vision) / range_min >= 8.0
loop / orbit (vision) / range_min >= 8.0
```

**Challenge:** cost-free and can fail. The threshold must come from the owner, not from today's
measured value, or the criterion just certifies the status quo.

## P3. Audit F-006: separation against faster intruders

**Why:** SYS-06 is evidenced only against the default 8 m/s target; the statement should bound
the intruder's speed (audit F-006), and the evidence should reach that bound.

**Scenarios** (add to `SCENARIOS` in `src/drone_track/evaluate.py`):
```python
"intruder-15":   ("straight intruder at 15 m/s", {"trajectory": "straight", "target_speed": 15.0}),
"intruder-25":   ("straight intruder at 25 m/s", {"trajectory": "straight", "target_speed": 25.0}),
```
Limitation: `straight` heads in a random direction per seed, so the closing geometry varies.
A head-on case needs the heading to be controllable (a small extension of G2-sized effort).

```toml
[campaigns.loop-separate-15]
command = "/workspace/.venv/bin/drone-eval loop --modes separate --scenarios intruder-15 --seeds 8 --out {out}"
output = "loop.json"
estimate_minutes = 3

[campaigns.loop-separate-25]
command = "/workspace/.venv/bin/drone-eval loop --modes separate --scenarios intruder-25 --seeds 8 --out {out}"
output = "loop.json"
estimate_minutes = 3
```
ACCEPTANCE (after SYS-06 states V; one campaign per speed works around G2):
```
loop-separate-15 / separate (vision) / too_close <= 0.01
loop-separate-25 / separate (vision) / too_close <= 0.01
```

**Challenge:** the 25 m/s case may fail, and that is the point: it shows where V must be set.
The oracle row tells whether a failure is the law's limit or estimation's.

## P4. Audit F-004: bound on flying on prediction (needs G3)

**Scenario:** baseline and figure8 in follow and separate modes, camera blanked from t = 8 s to
t = 10 s (`dropout=(8.0, 10.0)`), 5 seeds.

**New metric** for `summarise()`: `blind_flight_s`, the longest time guidance commanded more
than `min_authority` while the estimate had no measurement for over T s.

ACCEPTANCE (with T chosen in the new requirement):
```
loop-dropout / * (vision) / blind_flight_s <= T
```

**Challenge:** would fail today if T < 1.5 s, which is exactly the gap the audit found.

## P5. SYS-06 residual: a larger or smaller intruder than assumed (needs G4)

**Why:** the only remaining separation violation happened with range read 5 m long. A real
intruder smaller than the assumed 0.38 m span reads farther than it is: the realistic cause.

**Scenarios:** separate mode, `target_span_scale` 0.7, 1.0 and 1.3 (a 0.27 m, 0.38 m and 0.49 m
drone), 6 seeds each.

ACCEPTANCE:
```
loop-span-small / separate (vision) / too_close <= 0.01
```

**Challenge:** expected to fail at 0.7 with today's code: the estimator has no way to know the
size. That would turn an unstated assumption ("the intruder is our size") into either a stated
operating condition or a design change (e.g. margin scaled by size uncertainty).

## Recommended order

1. **P2**: free, two lines, after the owner sets the threshold.
2. **G1 + P1**: a small flag, then 12 minutes; gives SYS-02/SYS-03 real margin evidence.
3. **G4 + P5**: small change, likely to reveal a real limitation.
4. **P3**: needs only scenario entries (plus G1 to be cheap).
5. **G3 + P4**: medium change; do it together with the new requirement from audit F-004.
