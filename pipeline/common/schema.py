from __future__ import annotations

import json
from pathlib import Path

import jsonschema

from .config import SCHEMA, STORYBOARD
from .types import Storyboard


def load_storyboard(path: Path = STORYBOARD) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate_storyboard(data: dict, schema_path: Path = SCHEMA) -> None:
    with open(schema_path, encoding="utf-8") as f:
        schema = json.load(f)
    jsonschema.validate(instance=data, schema=schema)


def load_and_validate(path: Path = STORYBOARD) -> Storyboard:
    data = load_storyboard(path)
    validate_storyboard(data)
    return Storyboard.model_validate(data)