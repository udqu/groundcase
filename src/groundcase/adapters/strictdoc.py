"""Read requirements and hazards authored in StrictDoc (.sdoc).

StrictDoc's JSON export is used as the boundary, not its internal Python API: the export
is documented and versioned, and StrictDoc validates the documents (grammar, field
choices, link targets) before it writes anything.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..model import Item

GRAMMAR_FILE = Path(__file__).resolve().parent.parent / "grammar" / "groundcase.sgra"


class StrictDocError(Exception):
    pass


def _strictdoc_bin() -> str:
    local = Path(sys.executable).parent / "strictdoc"
    if local.exists():
        return str(local)
    found = shutil.which("strictdoc")
    if not found:
        raise StrictDocError("strictdoc is not installed (pip install strictdoc)")
    return found


def source_files(paths: list[Path]) -> list[Path]:
    files = []
    for p in paths:
        if p.is_file():
            files.append(p)
        else:
            files += sorted(p.rglob("*.sdoc")) + sorted(p.rglob("*.sgra"))
    return files


def fingerprint(paths: list[Path]) -> str:
    """sha256 over every authored requirements file: records which version was assessed."""
    h = hashlib.sha256()
    for f in source_files(paths):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def export_json(paths: list[Path], cache_dir: Path) -> dict:
    fp = fingerprint(paths)
    cached = cache_dir / f"strictdoc-{fp[:16]}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    out = cache_dir / "strictdoc-export"
    if out.exists():
        shutil.rmtree(out)
    cmd = [_strictdoc_bin(), "export", "--formats", "json", "--no-parallelization",
           "--output-dir", str(out), *map(str, paths)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-6:])
        raise StrictDocError(f"StrictDoc rejected the requirements:\n{tail}")
    data = json.loads((out / "json" / "index.json").read_text())
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(data))
    return data


def _locate_uids(paths: list[Path]) -> dict[str, tuple[Path, int]]:
    where = {}
    pat = re.compile(r"^UID:\s*(\S+)\s*$")
    for f in source_files(paths):
        if f.suffix != ".sdoc":
            continue
        for i, line in enumerate(f.read_text().splitlines(), 1):
            m = pat.match(line)
            if m:
                where[m.group(1)] = (f, i)
    return where


def _lines(text: str | None) -> list[str]:
    return [s.strip() for s in (text or "").splitlines() if s.strip() and not s.strip().startswith("#")]


def _walk(nodes):
    for n in nodes:
        yield n
        yield from _walk(n.get("NODES", []))


def load_items(paths: list[Path], cache_dir: Path) -> list[Item]:
    data = export_json(paths, cache_dir)
    where = _locate_uids(paths)
    items = []
    for doc in data.get("DOCUMENTS", []):
        for n in _walk(doc.get("NODES", [])):
            kind = n.get("_NODE_TYPE")
            if kind not in ("REQUIREMENT", "HAZARD") or "UID" not in n:
                continue
            uid = n["UID"]
            src, line = where.get(uid, (paths[0], None))
            parents, mitigates = [], []
            for rel in n.get("RELATIONS", []):
                if rel.get("TYPE") != "Parent":
                    continue
                (mitigates if rel.get("ROLE") == "Mitigates" else parents).append(rel["VALUE"])
            items.append(Item(
                uid=uid, kind=kind, title=n.get("TITLE", ""),
                statement=(n.get("STATEMENT") or "").strip(), source=src, line=line,
                tier=n.get("TIER"), severity=n.get("SEVERITY"),
                methods=[m.strip() for m in (n.get("VERIFICATION") or "").split(",") if m.strip()],
                acceptance=_lines(n.get("ACCEPTANCE")),
                implemented_in=_lines(n.get("IMPLEMENTED_IN")),
                parents=parents, mitigates=mitigates,
                rationale=(n.get("RATIONALE") or "").strip() or None,
            ))
    return items
