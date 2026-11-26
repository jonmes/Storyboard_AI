from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from rich.console import Console

from ..backends.music import get_music_backend
from ..common.cache import hash_inputs, is_cached, write_meta
from ..common.config import MUSIC_DIR
from ..common.logging import timed_call
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()


def run(sb: Optional[Storyboard] = None, force: bool = False):
    if sb is None:
        sb = load_and_validate()
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    backend = get_music_backend()
    out = MUSIC_DIR / "score.wav"
    params = {"caption": sb.music.caption, "duration": sb.music.duration,
              "tempo": sb.music.tempo, "key": sb.music.key, "backend": backend.name}
    h = hash_inputs(params)
    if (not force) and is_cached(out, h):
        console.print("[cyan]cached[/cyan] score")
        return
    t0 = time.time()
    try:
        with timed_call("music", None, backend.name, params, str(out)):
            backend.generate(sb.music.caption, sb.music.duration, out,
                             tempo=sb.music.tempo, key=sb.music.key, lyrics=sb.music.lyrics)
        write_meta(out, h, {"stage": "music", "backend": backend.name})
        console.print(f"[green]ok[/green] score ({time.time()-t0:.1f}s) via {backend.name}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]fail[/red] score: {exc}")