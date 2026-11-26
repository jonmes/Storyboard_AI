from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Optional

import httpx
from rich.console import Console

from ..common.cache import hash_inputs, is_cached, write_meta
from ..common.config import (
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    KEYFRAMES_DIR,
    REFERENCE,
)
from ..common.logging import timed_call
from ..common.retry import retry
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"  # Cloudflare Workers AI model id (adjust if needed)


import base64 as _b64

def _flux(prompt: str, seed: Optional[int]) -> bytes:
    if not (CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN):
        raise RuntimeError("Cloudflare credentials missing; set CLOUDFLARE_ACCOUNT_ID/TOKEN in .env")
    url = f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run/{MODEL}"
    headers = {"Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"}

    def call():
        # FLUX.2 klein requires multipart/form-data, not JSON
        files = {"prompt": (None, prompt)}
        if seed is not None:
            files["seed"] = (None, str(seed))
        r = httpx.post(url, files=files, headers=headers, timeout=120)
        r.raise_for_status()
        data = r.json()
        if not data.get("success", True):
            raise RuntimeError(data.get("errors"))
        b64 = data["result"]["image"]
        return _b64.b64decode(b64)

    return retry(call)


def run(sb: Optional[Storyboard] = None, shot_id: Optional[str] = None, force: bool = False):
    if sb is None:
        sb = load_and_validate()
    KEYFRAMES_DIR.mkdir(parents=True, exist_ok=True)
    style = sb.styleBlock
    char_desc = sb.characterSheet.description if sb.characterSheet else ""
    for shot in sb.shots:
        if shot_id and shot.id != shot_id:
            continue
        out = KEYFRAMES_DIR / f"{shot.id}.png"
        params = {"model": MODEL, "seed": shot.keyframe.seed}
        h = hash_inputs({"prompt": shot.keyframe.prompt, "style": style, "char": char_desc,
                        "refs": shot.keyframe.referenceImages, "seed": shot.keyframe.seed})
        if (not force) and is_cached(out, h):
            console.print(f"[cyan]cached[/cyan] {shot.id}")
            continue
        full_prompt = f"{shot.keyframe.prompt}. Style: {style}. Character: {char_desc}."
        if shot.keyframe.negative:
            full_prompt += f" Avoid: {shot.keyframe.negative}."
        t0 = time.time()
        try:
            with timed_call("keyframes", shot.id, MODEL, params, str(out)):
                data = _flux(full_prompt, shot.keyframe.seed)
                out.write_bytes(data)
            write_meta(out, h, {"stage": "keyframes", "model": MODEL, "seed": shot.keyframe.seed})
            console.print(f"[green]ok[/green] {shot.id} ({time.time()-t0:.1f}s)")
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]fail[/red] {shot.id}: {exc}")