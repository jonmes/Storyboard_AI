from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional


def hash_inputs(payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def meta_path(artifact: Path) -> Path:
    return artifact.with_suffix(artifact.suffix + ".meta.json")


def is_cached(artifact: Path, input_hash: str) -> bool:
    mp = meta_path(artifact)
    if not (artifact.exists() and mp.exists()):
        return False
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    return meta.get("inputHash") == input_hash


def write_meta(artifact: Path, input_hash: str, meta: Dict[str, Any]) -> None:
    mp = meta_path(artifact)
    payload = {"inputHash": input_hash, **meta}
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)