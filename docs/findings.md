# Writing findings

Skills report findings as JSON (schema: `src/groundcase/schemas/findings.schema.json`).
`groundcase findings validate <file>` rejects any finding whose citations don't resolve.

```json
{
  "schema": "groundcase/findings/v1",
  "produced_by": {"skill": "verification-gaps", "skill_version": "0.1.0", "model": "<exact model ID>"},
  "scope": "All 8 requirements of stopbot at commit 4f2c1a9, evidence EV-...-tests and EV-...-campaign-stopbot.",
  "assumptions": ["The 1-D simulator's wet-floor friction (0.15) is representative of the warehouse floor (unconfirmed)."],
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
        {"type": "test", "ref": "tests/test_controller.py::test_a_silent_sensor_is_detected_as_a_fault"},
        {"type": "item", "ref": "SR-2"}
      ],
      "recommendation": "Add a test that simulates a sensor dropout and asserts the robot stops short of the obstacle.",
      "challenge": {"status": "survived", "note": "The dropout campaign does check collisions, so SR-2 is covered by simulation; the finding is about the test alone."}
    }
  ]
}
```

## Citation types

| type | ref | resolved against |
|---|---|---|
| `item` | `SR-2` | requirement or hazard IDs |
| `file` | `path`, `path:12` or `path:12-30` | system root, case folder, then any `[citations] extra_roots`; line range must exist, and an optional `quote` must appear in it |
| `test` | `tests/test_x.py::test_y` | tests found by the marker scan |
| `evidence` | `EV-...` | records in `evidence/` |
| `gap` | `FAILING:SR-1#2` | gaps in the *current* trace |

Each finding must cite at least one `file`, `test`, `evidence` or `gap`. A finding that cites
only requirement IDs is an opinion, not a review.

## Pin code citations with a quote

Line numbers drift as code changes. Give every `file` citation into code a short `quote`: a
distinctive fragment of the cited lines (whitespace is ignored). If the code moves, validation
fails and says where the text went:

```
F-001: quote 'while not ctl.step(None, 1.0, 0.01).fault:' not found at
       tests/test_controller.py:28; it appears at line 29
```

A case can let findings cite files outside the system and the case folder, such as Groundcase's
own domain packs:

```toml
[citations]
extra_roots = ["../groundcase"]     # relative to the case folder
```

## Rules

- One falsifiable claim per finding. If it can't be shown wrong, it isn't a finding.
- Severity follows the skill's table; safety-related subjects (⚠ in the trace) raise it.
- Record the red-team result in `challenge`. Findings that didn't survive are deleted, not kept as withdrawn.
- `produced_by.model` is the exact model ID. Assessments record it, so the run can be reproduced and compared.
