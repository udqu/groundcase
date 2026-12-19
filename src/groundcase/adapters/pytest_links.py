"""Links from tests to requirements, and test results.

Links are read *statically* from ``@pytest.mark.verifies("REQ-1", ...)`` markers, so the
system under assessment needs no Groundcase plugin and nothing has to run to see them.
Results come from pytest's standard JUnit XML.

Supported marker placements: on a test function or method, on a test class, and as a
module-level ``pytestmark = pytest.mark.verifies(...)`` (or a list containing it).
"""
from __future__ import annotations

import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..model import TestLink


def _is_verifies(node: ast.expr) -> list[str] | None:
    """IDs if ``node`` is ``[pytest.]mark.verifies("A", "B")``, else None."""
    if not isinstance(node, ast.Call):
        return None
    f = node.func
    if not (isinstance(f, ast.Attribute) and f.attr == "verifies"):
        return None
    base = f.value
    if not ((isinstance(base, ast.Attribute) and base.attr == "mark")
            or (isinstance(base, ast.Name) and base.id == "mark")):
        return None
    return [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]


def _marks(decorators: list[ast.expr]) -> list[str]:
    ids: list[str] = []
    for d in decorators:
        ids += _is_verifies(d) or []
    return ids


def _module_marks(tree: ast.Module) -> list[str]:
    ids: list[str] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets):
            vals = stmt.value.elts if isinstance(stmt.value, (ast.List, ast.Tuple)) else [stmt.value]
            for v in vals:
                ids += _is_verifies(v) or []
    return ids


def test_files(root: Path, test_dirs: list[str]) -> list[Path]:
    files: list[Path] = []
    for d in test_dirs:
        base = root / d
        files += sorted(set(base.rglob("test_*.py")) | set(base.rglob("*_test.py")))
    return files


def scan(root: Path, test_dirs: list[str]) -> list[TestLink]:
    """Every test function found, with the IDs it verifies (possibly none)."""
    links = []
    for f in test_files(root, test_dirs):
        rel = f.relative_to(root).as_posix()
        tree = ast.parse(f.read_text(), filename=str(f))
        module_ids = _module_marks(tree)

        def visit(body, prefix: str, inherited: list[str]):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                    ids = inherited + _marks(node.decorator_list)
                    links.append(TestLink(f"{rel}::{prefix}{node.name}", rel, node.lineno,
                                          list(dict.fromkeys(ids))))
                elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                    visit(node.body, f"{prefix}{node.name}::", inherited + _marks(node.decorator_list))

        visit(tree.body, "", module_ids)
    return links


_PARAMS = re.compile(r"\[.*\]$")


def _nodeid(classname: str, name: str, root: Path) -> str:
    parts = classname.split(".")
    for k in range(len(parts), 0, -1):
        path = "/".join(parts[:k]) + ".py"
        if (root / path).is_file():
            return "::".join([path, *parts[k:], _PARAMS.sub("", name)])
    return f"{classname}::{_PARAMS.sub('', name)}"


def parse_junit(xml_path: Path, root: Path) -> dict[str, dict]:
    """``{nodeid: {"outcome": passed|failed|skipped, "cases": n, "failed": k}}``.

    Parametrised cases are folded into their function: it fails if any case fails.
    """
    out: dict[str, dict] = {}
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        nid = _nodeid(tc.get("classname", ""), tc.get("name", ""), root)
        if tc.find("failure") is not None or tc.find("error") is not None:
            o = "failed"
        elif tc.find("skipped") is not None:
            o = "skipped"
        else:
            o = "passed"
        r = out.setdefault(nid, {"cases": 0, "failed": 0, "skipped": 0})
        r["cases"] += 1
        r["failed"] += o == "failed"
        r["skipped"] += o == "skipped"
    for r in out.values():
        r["outcome"] = ("failed" if r["failed"] else
                        "skipped" if r["skipped"] == r["cases"] else "passed")
    return out
