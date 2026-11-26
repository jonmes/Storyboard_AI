from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Protocol

from ..common.config import WAN_ENDPOINT, WAN_API_TOKEN


class VideoBackend(Protocol):
    name: str
    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path) -> Path: ...


class KenBurnsBackend:
    """Always-available fallback: slow pan/zoom over a still image."""
    name = "kenburns"

    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path) -> Path:
        # 24 fps, zoompan slow push-in, then encode
        vf = (
            "zoompan=z='min(zoom+0.0015,1.12)':x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24,"
            "scale=1280:720,format=yuv420p"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loop", "1", "-i", str(keyframe),
             "-vf", vf, "-t", str(duration), "-c:v", "libx264", "-r", "24", str(out)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return out


class HttpWanBackend:
    name = "wan-http"

    def __init__(self, endpoint: str, token: str):
        self.endpoint = endpoint
        self.token = token

    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path) -> Path:
        import httpx

        with open(keyframe, "rb") as f:
            files = {"image": (keyframe.name, f, "image/png")}
            data = {"prompt": motion_prompt, "duration": duration}
            headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
            r = httpx.post(self.endpoint, data=data, files=files, headers=headers, timeout=600)
            r.raise_for_status()
        out.write_bytes(r.content)
        return out


def get_video_backend():
    if WAN_ENDPOINT:
        return HttpWanBackend(WAN_ENDPOINT, WAN_API_TOKEN)
    return KenBurnsBackend()