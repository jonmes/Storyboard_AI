from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Optional, Protocol

from ..common.config import WAN_ENDPOINT, WAN_API_TOKEN


def still_filter(w: int, h: int, fps: int = 24) -> str:
    """Static shot: fit the whole image inside the frame (no zoom, no crop)."""
    return (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},format=yuv420p")


class VideoBackend(Protocol):
    name: str
    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path,
                 ken_burns: Optional[Any] = None) -> Path: ...


class StillBackend:
    """Always-available fallback: holds the full keyframe on screen (no zoom/pan)."""
    name = "still"

    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path,
                 ken_burns: Optional[Any] = None) -> Path:
        w, h = 1280, 720
        subprocess.run(
            ["ffmpeg", "-y", "-loop", "1", "-i", str(keyframe),
             "-vf", still_filter(w, h), "-t", str(duration), "-c:v", "libx264",
             "-tune", "stillimage", "-r", "24", "-an", str(out)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return out


class HttpWanBackend:
    name = "wan-http"

    def __init__(self, endpoint: str, token: str):
        self.endpoint = endpoint
        self.token = token

    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path,
                 ken_burns: Optional[Any] = None) -> Path:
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
    return StillBackend()