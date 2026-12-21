# Writing findings

Skills report findings as JSON (schema: `src/groundcase/schemas/findings.schema.json`).
`groundcase findings validate <file>` rejects any finding whose citations don't resolve.

```json
{
  "schema": "groundcase/findings/v1",
  "produced_by": {"skill": "verification-gaps", "skill_version": "0.1.0", "model": "<exact model ID>"},
  "scope": "All 21 requirements of drone_track at commit 0957448, evidence EV-...-tests and 4 campaigns.",
  "assumptions": ["Campaign results imported from runs/eval reflect the current detector (unconfirmed)."],
  "findings": [
    {
      "id": "F-001",
      "title": "SYS-06 is verified only on perfect estimates",
      "severity": "high",
      "category": "weak-verification",
      "claim": "The only test linked to SYS-06 flies the separation law on perfect target estimates, so it cannot show the vision-based behaviour the requirement states.",
      "subjects": ["SYS-06"],
      "evidence": [
        {"type": "file", "ref": "tests/test_control.py:166-175", "quote": "r = _fly(g, target", "note": "uses _fly(), which feeds true state"},
        {"type": "file", "ref": "tests/test_control.py:22-24"},
        {"type": "gap", "ref": "FAILING:SYS-06#2"}
      ],
      "recommendation": "Add a closed-loop separate test on vision.",
      "challenge": {"status": "survived", "note": "Searched tests/ for 'separate': no closed-loop test exists."}
    }
  ]
}
```

## Citation types

| type | ref | resolved against |
|---|---|---|
| `item` | `SYS-06` | requirement or hazard IDs |
| `file` | `path`, `path:12` or `path:12-30` | system root, case folder, then any `[citations] extra_roots`; line range must exist, and an optional `quote` must appear in it |
| `test` | `tests/test_x.py::test_y` | tests found by the marker scan |
| `evidence` | `EV-...` | records in `evidence/` |
| `gap` | `FAILING:SYS-06#2` | gaps in the *current* trace |

Each finding must cite at least one `file`, `test`, `evidence` or `gap`. A finding that cites
only requirement IDs is an opinion, not a review.

## Pin code citations with a quote

Line numbers drift as code changes. Give every `file` citation into code a short `quote`: a
distinctive fragment of the cited lines (whitespace is ignored). If the code moves, validation
fails and says where the text went:

```
F-008: quote 'desired = est.position + d * a.hold_distance' not found at
       src/drone_track/control/guidance.py:311; it appears at line 320
```

A case can let findings cite files outside the system and the case folder, such as Groundcase's
own domain packs:

```toml
[citations]
extra_roots = ["../.."]     # relative to the case folder
```

## Rules

- One falsifiable claim per finding. If it can't be shown wrong, it isn't a finding.
- Severity follows the skill's table; safety-related subjects (⚠ in the trace) raise it.
- Record the red-team result in `challenge`. Findings that didn't survive are deleted, not kept as withdrawn.
- `produced_by.model` is the exact model ID. Assessments record it, so the run can be reproduced and compared.
