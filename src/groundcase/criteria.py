"""Machine-checkable acceptance criteria on campaign results.

A criterion is one line in a requirement's ACCEPTANCE field:

    <campaign> / <row glob> / <metric> <op> <number>

    loop / separate (vision) / too_close <= 0.01
    loop / * (vision) / in_view >= 0.99          every vision row must pass

The campaign's result is a two-level mapping ``{row: {metric: value}}``: one row per
scenario, mode or configuration. ``row glob`` uses shell wildcards. A glob that matches
no row is an error, never a pass: a vacuous criterion verifies nothing.
"""
from __future__ import annotations

import fnmatch
import operator
import re
from dataclasses import dataclass

OPS = {"<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt, "==": operator.eq}
_LINE = re.compile(r"^\s*([A-Za-z][\w-]*)\s*/\s*(.+?)\s*/\s*(\w+)\s*(<=|>=|==|<|>)\s*(\S+)\s*$")


class CriterionError(ValueError):
    pass


@dataclass(frozen=True)
class Criterion:
    text: str
    campaign: str
    rows: str
    metric: str
    op: str
    threshold: float


def parse(text: str) -> Criterion:
    m = _LINE.match(text)
    if not m:
        raise CriterionError(f"cannot parse criterion {text!r}; "
                             "expected '<campaign> / <row glob> / <metric> <op> <number>'")
    camp, rows, metric, op, num = m.groups()
    try:
        thr = float(num)
    except ValueError:
        raise CriterionError(f"{text!r}: threshold {num!r} is not a number") from None
    return Criterion(text.strip(), camp, rows, metric, op, thr)


@dataclass
class Outcome:
    criterion: Criterion
    passed: bool
    detail: str                       # human-readable: which rows failed, by how much
    failing_rows: dict[str, float]    # row -> measured value
    checked_rows: int


def evaluate(c: Criterion, result: dict) -> Outcome:
    rows = [r for r in result if fnmatch.fnmatchcase(r, c.rows)]
    if not rows:
        raise CriterionError(f"{c.text!r}: no row of campaign {c.campaign!r} matches "
                             f"{c.rows!r} (rows: {', '.join(result)})")
    fail: dict[str, float] = {}
    for r in rows:
        if c.metric not in result[r]:
            raise CriterionError(f"{c.text!r}: row {r!r} has no metric {c.metric!r}")
        v = result[r][c.metric]
        if not OPS[c.op](v, c.threshold):
            fail[r] = v
    if fail:
        worst = ", ".join(f"{r}: {v:.4g}" for r, v in fail.items())
        detail = f"{len(fail)}/{len(rows)} rows fail {c.metric} {c.op} {c.threshold:g} ({worst})"
    else:
        detail = f"{len(rows)}/{len(rows)} rows pass"
    return Outcome(c, not fail, detail, fail, len(rows))
