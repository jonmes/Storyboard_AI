from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Optional

from rich.console import Console

from ..backends.video import get_video_backend
from ..common.cache import hash_inputs, is_cached, write_meta
from ..common.config import KEYFRAMES_DIR, SHOTS_DIR
from ..common.logging import timed_call
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()


def _file_digest(path: Path) -> str:
    """Content hash of the keyframe, so a regenerated image invalidates its clip."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def run(sb: Optional[Storyboard] = None, shot_id: Optional[str] = None, force: bool = False):
    if sb is None:
        sb = load_and_validate()
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    backend = get_video_backend()
    for shot in sb.shots:
        if shot_id and shot.id != shot_id:
            continue
        kf = KEYFRAMES_DIR / f"{shot.id}.png"
        if not kf.exists():
            console.print(f"[yellow]skip[/yellow] {shot.id}: no keyframe")
            continue
        out = SHOTS_DIR / f"{shot.id}.mp4"
        dur = shot.duration_sec
        params = {"backend": backend.name, "motion": shot.video_prompt, "duration": dur}
        h = hash_inputs({"keyframe": _file_digest(kf), "motion": shot.video_prompt, "duration": dur,
                        "ken_burns": shot.ken_burns.model_dump() if hasattr(shot.ken_burns, "model_dump") else shot.ken_burns,
                        "backend": backend.name})
        if (not force) and is_cached(out, h):
            console.print(f"[cyan]cached[/cyan] {shot.id}")
            continue
        t0 = time.time()
        try:
            with timed_call("shots", shot.id, backend.name, params, str(out)):
                backend.generate(kf, shot.video_prompt, dur, out, ken_burns=shot.ken_burns)
            write_meta(out, h, {"stage": "shots", "backend": backend.name})
            console.print(f"[green]ok[/green] {shot.id} ({time.time()-t0:.1f}s) via {backend.name}")
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]fail[/red] {shot.id}: {exc}")