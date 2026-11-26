from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from rich.console import Console

from ..common.cache import hash_inputs
from ..common.config import (
    EDGE_TTS_VOICE,
    GEMINI_API_KEY,
    NARRATION_DIR,
    TTS_PROVIDER as ENV_TTS_PROVIDER,
)
from ..common.logging import log_run
from ..common.retry import retry
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()

MODEL_GEMINI_FLASH = "gemini-3.8-flash-tts"
MODEL_GEMINI_LITE = "gemini-3.8-flash-lite-tts"
MIN_GEMINI_INTERVAL = 22.0  # seconds, stays under 3 RPM

_LAST_GEMINI_CALL = 0.0


class DailyQuotaExhausted(Exception):
    pass


def _provider_chain(provider: Optional[str]) -> list[str]:
    p = (provider or ENV_TTS_PROVIDER or "auto").strip().lower()
    if p == "auto":
        # gemini-3.8-flash-tts RPD exhausted until tomorrow; start on lite
        return ["gemini-lite", "gtts"]
    if p in ("gemini", "gemini-full", "flash"):
        return ["gemini", "gemini-lite", "gtts"]
    if p in ("gemini-lite", "lite"):
        return ["gemini-lite", "gtts"]
    if p == "gtts":
        return ["gtts"]
    if p == "edge":
        return ["edge"]
    # allow comma-separated explicit list
    return [x.strip() for x in p.split(",") if x.strip()]


def _provider_model(provider: str) -> str:
    if provider == "gemini":
        return MODEL_GEMINI_FLASH
    if provider == "gemini-lite":
        return MODEL_GEMINI_LITE
    if provider == "edge":
        return f"edge-tts:{os.getenv('EDGE_TTS_VOICE', EDGE_TTS_VOICE)}"
    if provider == "gtts":
        return "gtts:am"
    return provider


def _is_daily_429(exc: Exception) -> bool:
    s = str(exc).lower()
    return ("perday" in s) or ("per day" in s) or ("daily" in s) or ("perdayperproject" in s)


def _is_per_minute_429(exc: Exception) -> bool:
    s = str(exc).lower()
    return ("resource_exhausted" in s) or ("429" in s) or ("per minute" in s) or ("perminute" in s)


def _pace_gemini():
    global _LAST_GEMINI_CALL
    now = time.time()
    wait = MIN_GEMINI_INTERVAL - (now - _LAST_GEMINI_CALL)
    if wait > 0:
        console.print(f"[dim]pacing: sleeping {wait:.1f}s for RPM limit[/dim]")
        time.sleep(wait)


def _gemini_tts(model: str, text: str, voice: str, style: str) -> bytes:
    global _LAST_GEMINI_CALL
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("google-genai not installed") from exc
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY missing")

    client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})

    # Style is intentionally NOT embedded in the transcript (it would be spoken aloud).
    # Gemini TTS ignores it here; speech_metadata is unsupported on this endpoint.
    prompt_text = text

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

    def _call_once():
        global _LAST_GEMINI_CALL
        _pace_gemini()
        _LAST_GEMINI_CALL = time.time()
        resp = client.models.generate_content(
            model=model,
            contents=prompt_text,
            config=config,
        )
        for cand in getattr(resp, "candidates", []) or []:
            for part in getattr(cand.content, "parts", []) or []:
                if getattr(part, "inline_data", None):
                    return part.inline_data.data
        raise RuntimeError("no audio in response")

    # per-minute: back off and retry up to 2 times; daily: fail fast
    last_exc = None
    for attempt in range(3):
        try:
            return _call_once()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if _is_daily_429(exc):
                raise DailyQuotaExhausted(str(exc))
            if _is_per_minute_429(exc) and attempt < 2:
                backoff = 30 * (attempt + 1)
                console.print(f"[yellow]429 per-minute; backing off {backoff}s (attempt {attempt+1}/2)[/yellow]")
                time.sleep(backoff)
                continue
            break
    assert last_exc is not None
    raise last_exc


def _edge_tts_to_wav(text: str, out_wav: Path):
    voice = os.getenv("EDGE_TTS_VOICE", EDGE_TTS_VOICE)
    mp3 = out_wav.with_suffix(".mp3")
    subprocess.run(
        [sys.executable, "-m", "edge_tts", "--voice", voice, "--text", text, "--write-media", str(mp3)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if mp3.exists():
        mp3.unlink()


def _gtts_to_wav(text: str, out_wav: Path):
    from gtts import gTTS

    mp3 = out_wav.with_suffix(".mp3")
    tts = gTTS(text=text, lang="am")
    tts.save(str(mp3))
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if mp3.exists():
        mp3.unlink()


def _publish(src: Path, canonical: Path) -> None:
    """Make <shot>.wav (what assembly reads) match the current line's cached audio."""
    if canonical.exists() and canonical.read_bytes() == src.read_bytes():
        return
    shutil.copyfile(src, canonical)


def run(sb: Optional[Storyboard] = None, shot_id: Optional[str] = None,
        force: bool = False, tts_provider: Optional[str] = None):
    global MODEL_GEMINI_FLASH
    if sb is None:
        sb = load_and_validate()
    if getattr(sb, "narration_config", None) and sb.narration_config.model:
        MODEL_GEMINI_FLASH = sb.narration_config.model
    NARRATION_DIR.mkdir(parents=True, exist_ok=True)
    chain = _provider_chain(tts_provider)

    nc = getattr(sb, "narration_config", None)
    default_voice = nc.voice_name if nc else "Kore"
    default_style = nc.style_instruction if nc else ""

    for shot in sb.shots:
        if shot_id and shot.id != shot_id:
            continue
        text = shot.narration_am
        voice = default_voice
        style = default_style
        success = False

        canonical = NARRATION_DIR / f"{shot.id}.wav"

        def _cache_path(provider: str) -> Path:
            key = hash_inputs({
                "shot_id": shot.id,
                "text": text,
                "model": _provider_model(provider),
                "voice": voice,
                "style": style,
            })
            return NARRATION_DIR / f"{shot.id}_{key[:10]}.wav"

        # Cache check across the whole provider chain first, so a line voiced by a
        # fallback provider is not re-requested from the primary on every run.
        if not force:
            hit = next(((p, _cache_path(p)) for p in chain
                        if _cache_path(p).exists() and _cache_path(p).stat().st_size > 0), None)
            if hit:
                _publish(hit[1], canonical)
                console.print(f"[cyan]cached[/cyan] {shot.id} ({hit[0]})")
                continue

        for provider in chain:
            model_label = _provider_model(provider)
            cached_path = _cache_path(provider)

            t0 = time.time()
            fallback_reason = None
            try:
                if provider == "edge":
                    _edge_tts_to_wav(text, cached_path)
                elif provider == "gtts":
                    _gtts_to_wav(text, cached_path)
                else:
                    model = model_label
                    data = _gemini_tts(model, text, voice, style)
                    cached_path.write_bytes(data)

                _publish(cached_path, canonical)

                latency_ms = int((time.time() - t0) * 1000)
                log_run({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "stage": "narration",
                    "shot": shot.id,
                    "provider": provider,
                    "model": model_label,
                    "voice": voice,
                    "latency_ms": latency_ms,
                    "cached": False,
                    "fallback_reason": fallback_reason,
                    "status": "ok",
                    "artifact": str(cached_path),
                })
                console.print(f"[green]ok[/green] {shot.id} via {provider} ({latency_ms}ms)")
                success = True
                break
            except DailyQuotaExhausted as exc:
                fallback_reason = "daily_quota_exhausted"
                log_run({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "stage": "narration",
                    "shot": shot.id,
                    "provider": provider,
                    "model": model_label,
                    "voice": voice,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "cached": False,
                    "fallback_reason": fallback_reason,
                    "status": "error",
                    "error": str(exc)[:300],
                })
                console.print(f"[yellow]daily quota exhausted for {provider}; falling back[/yellow]")
                continue
            except Exception as exc:  # noqa: BLE001
                fallback_reason = "error"
                log_run({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "stage": "narration",
                    "shot": shot.id,
                    "provider": provider,
                    "model": model_label,
                    "voice": voice,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "cached": False,
                    "fallback_reason": fallback_reason,
                    "status": "error",
                    "error": repr(exc)[:300],
                })
                console.print(f"[red]fail[/red] {shot.id} via {provider}: {exc}")
                continue

        if not success:
            console.print(f"[red]all providers failed for {shot.id}[/red]")