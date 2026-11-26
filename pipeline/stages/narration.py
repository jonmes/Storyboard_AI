from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from rich.console import Console

from ..common.cache import hash_inputs, is_cached, write_meta
from ..common.config import GEMINI_API_KEY, NARRATION_DIR
from ..common.logging import timed_call
from ..common.retry import retry
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()
MODEL = "gemini-3.8-flash-tts"  # Gemini TTS model (free tier)


def _tts(text: str, voice: str, style: str, language: str) -> bytes:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY missing")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("google-genai not installed") from exc
    client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})

    def call():
        prompt_text = text
        if style:
            prompt_text = f"Say {style}: {text}"
        speech_cfg = None
        if voice and voice not in ("default", ""):
            speech_cfg = types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                )
            )
        config = types.GenerateContentConfig(response_modalities=["AUDIO"])
        if speech_cfg is not None:
            config.speech_config = speech_cfg
        resp = client.models.generate_content(
            model=MODEL,
            contents=prompt_text,
            config=config,
        )
        for cand in getattr(resp, "candidates", []) or []:
            for p in getattr(cand.content, "parts", []) or []:
                if getattr(p, "inline_data", None):
                    return p.inline_data.data
        raise RuntimeError("no audio in response")

    return retry(call)


def run(sb: Optional[Storyboard] = None, shot_id: Optional[str] = None, force: bool = False):
    if sb is None:
        sb = load_and_validate()
    NARRATION_DIR.mkdir(parents=True, exist_ok=True)
    for shot in sb.shots:
        if shot_id and shot.id != shot_id:
            continue
        out = NARRATION_DIR / f"{shot.id}.wav"
        params = {"voice": shot.narration.voice, "style": shot.narration.style, "lang": sb.language}
        h = hash_inputs({"text": shot.narration.text, "voice": shot.narration.voice,
                        "style": shot.narration.style, "lang": sb.language})
        if (not force) and is_cached(out, h):
            console.print(f"[cyan]cached[/cyan] {shot.id}")
            continue
        t0 = time.time()
        try:
            with timed_call("narration", shot.id, MODEL, params, str(out)):
                data = _tts(shot.narration.text, shot.narration.voice or "default",
                            shot.narration.style, sb.language)
                out.write_bytes(data)
            write_meta(out, h, {"stage": "narration", "model": MODEL})
            console.print(f"[green]ok[/green] {shot.id} ({time.time()-t0:.1f}s)")
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]fail[/red] {shot.id}: {exc}")