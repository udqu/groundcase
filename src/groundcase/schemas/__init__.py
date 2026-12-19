"""JSON Schemas for everything Groundcase generates or accepts from agents."""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import jsonschema

_DIR = Path(__file__).resolve().parent


@cache
def load(name: str) -> dict:
    return json.loads((_DIR / f"{name}.schema.json").read_text())


def errors(doc: dict, name: str) -> list[str]:
    v = jsonschema.Draft202012Validator(load(name))
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(e.absolute_path))]


def validate(doc: dict, name: str) -> None:
    errs = errors(doc, name)
    if errs:
        raise ValueError(f"invalid {name} record:\n  " + "\n  ".join(errs))
