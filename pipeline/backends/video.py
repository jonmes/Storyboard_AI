from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Optional, Protocol

from ..common.config import WAN_ENDPOINT, WAN_API_TOKEN


class VideoBackend(Protocol):
    name: str
    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path,
                 ken_burns: Optional[Any] = None) -> Path: ...


class KenBurnsBackend:
    """Always-available fallback: cinematic zoom/pan over a still image."""
    name = "kenburns"

    def _vf(self, w: int, h: int, duration: float, ken_burns: Optional[Any]) -> str:
        mode = "zoom_in"
        zoom_end = 1.10
        if ken_burns is not None:
            mode = getattr(ken_burns, "mode", None) or (ken_burns.get("mode") if isinstance(ken_burns, dict) else mode)
            ze = getattr(ken_burns, "zoom_end", None)
            if ze is None and isinstance(ken_burns, dict):
                ze = ken_burns.get("zoom_end")
            if ze is not None:
                zoom_end = float(ze)
        # Keep zoom calm and smooth
        zoom_end = min(zoom_end, 1.05)
        frames = max(2, int(duration * 24))
        # Smooth, constant-rate zoom (calm)
        if mode == "zoom_out":
            z = f"{zoom_end}-( {zoom_end}-1)*on/{frames-1}"
        else:
            z = f"1+({zoom_end}-1)*on/{frames-1}"
        # pan offsets (smooth linear)
        if mode == "pan_right":
            x = f"(iw-iw/zoom)*on/{frames-1}"
            y = "ih/2-(ih/zoom/2)"
        elif mode == "pan_left":
            x = f"(iw-iw/zoom)*(1-on/{frames-1})"
            y = "ih/2-(ih/zoom/2)"
        elif mode == "pan_up":
            x = "iw/2-(iw/zoom/2)"
            y = f"(ih-ih/zoom)*(1-on/{frames-1})"
        elif mode == "pan_down":
            x = "iw/2-(iw/zoom/2)"
            y = f"(ih-ih/zoom)*on/{frames-1}"
        else:
            x = "iw/2-(iw/zoom/2)"
            y = "ih/2-(ih/zoom/2)"
        return (f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps=24,"
                f"scale={w}:{h}:flags=lanczos,format=yuv420p")

    def generate(self, keyframe: Path, motion_prompt: str, duration: float, out: Path,
                 ken_burns: Optional[Any] = None) -> Path:
        w, h = 1280, 720
        vf = self._vf(w, h, duration, ken_burns)
        subprocess.run(
            ["ffmpeg", "-y", "-loop", "1", "-i", str(keyframe),
             "-vf", vf, "-t", str(duration), "-c:v", "libx264", "-r", "24", "-an", str(out)],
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
    return KenBurnsBackend()