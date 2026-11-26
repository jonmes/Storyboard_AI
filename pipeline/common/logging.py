from __future__ import annotations

import json
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from .config import RUNS_LOG


def log_run(entry: Dict[str, Any]) -> None:
    RUNS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(RUNS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


@contextmanager
def timed_call(stage: str, shot: Optional[str], model: str, params: Dict[str, Any], artifact: Optional[str] = None):
    start = time.time()
    record: Dict[str, Any] = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "stage": stage,
        "shot": shot,
        "model": model,
        "params": params,
        "artifact": artifact,
    }
    try:
        yield record
        record["status"] = record.pop("status", "ok")
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = repr(exc)
        raise
    finally:
        record["latency_s"] = round(time.time() - start, 3)
        log_run(record)