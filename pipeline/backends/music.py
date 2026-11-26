from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Protocol

from ..common.config import ACESTEP_ENDPOINT, ACESTEP_API_TOKEN


class MusicBackend(Protocol):
    name: str
    def generate(self, caption: str, duration: float, out: Path, tempo=None, key=None, lyrics=None) -> Path: ...


class SilentFallbackBackend:
    name = "silent"

    def generate(self, caption, duration, out, tempo=None, key=None, lyrics=None):
        # Generate silence so assembly still works; logged as fallback.
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
             "-t", str(duration), str(out)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return out


class ClassicalSynthBackend:
    """Local fallback: soft piano + strings classical underscore (no network)."""
    name = "classical-synth"

    def __init__(self, seed: int = 8801):
        self.seed = seed

    def generate(self, caption, duration, out, tempo=None, key=None, lyrics=None):
        from .classical import render
        return render(duration, Path(out), tempo=tempo, key=key, seed=self.seed)


class HttpAceStepBackend:
    name = "acestep-http"

    def __init__(self, endpoint: str, token: str):
        self.endpoint = endpoint
        self.token = token

    def generate(self, caption, duration, out, tempo=None, key=None, lyrics=None):
        import httpx

        payload = {"caption": caption, "duration": duration, "tempo": tempo, "key": key, "lyrics": lyrics}
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        r = httpx.post(self.endpoint, json=payload, headers=headers, timeout=600)
        r.raise_for_status()
        out.write_bytes(r.content)
        return out


def get_music_backend():
    if ACESTEP_ENDPOINT:
        return HttpAceStepBackend(ACESTEP_ENDPOINT, ACESTEP_API_TOKEN)
    return ClassicalSynthBackend()