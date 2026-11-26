from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path
from typing import List, Optional, Tuple

from rich.console import Console

from ..common.cache import hash_inputs, is_cached, write_meta
from ..common.config import (
    FINAL_DIR,
    KEYFRAMES_DIR,
    MUSIC_DIR,
    NARRATION_DIR,
    SHOTS_DIR,
)
from ..common.logging import timed_call
from ..common.schema import load_and_validate
from ..common.types import Storyboard

console = Console()

VOICE_LUFS = -16.0   # narration reference loudness
MUSIC_VOLUME = 0.2   # background score amplitude relative to the narration (0.2 = 20%, about -14 dB)
FINAL_LUFS = -14.0   # delivery loudness

RATIOS = {"9:16": (1080, 1920), "16:9": (1920, 1080)}


def _run(cmd: List[str], check: bool = True):
    return subprocess.run(cmd, check=check, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _audio_duration(path: Path) -> float:
    try:
        with wave.open(str(path)) as w:
            return w.getnframes() / w.getframerate()
    except Exception:  # noqa: BLE001
        return 0.0


def _scale_filter(w: int, h: int) -> str:
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"


def _normalize_clip(src: Path, out: Path, w: int, h: int, dur: float):
    _run(["ffmpeg", "-y", "-i", str(src), "-vf", _scale_filter(w, h),
          "-r", "24", "-t", str(dur), "-c:v", "libx264", "-an", str(out)])


def _still_clip(kf: Path, out: Path, w: int, h: int, dur: float):
    _run(["ffmpeg", "-y", "-loop", "1", "-i", str(kf), "-vf", _scale_filter(w, h),
          "-t", str(dur), "-c:v", "libx264", "-tune", "stillimage", "-r", "24", "-an", str(out)])


def _make_endcard_png(path: Path, title: str, disclosure: str, bg_hex: str, text_hex: str, w: int, h: int):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (w, h), bg_hex)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 48)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
        small = font
    draw.text((w // 2, h // 2 - 40), title, fill=text_hex, font=font, anchor="mm")
    draw.text((w // 2, h // 2 + 40), disclosure, fill=text_hex, font=small, anchor="mm")
    img.save(path)


def _make_endcard_clip(png: Path, out: Path, dur: float):
    _run(["ffmpeg", "-y", "-loop", "1", "-i", str(png), "-f", "lavfi",
          "-i", "anullsrc=r=44100:cl=stereo", "-t", str(dur),
          "-c:v", "libx264", "-r", "24", "-c:a", "aac", "-shortest", str(out)])


def _concat_clips(clips: List[Path], out: Path):
    lst = out.parent / "concat.txt"
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write(f"file '{c.resolve()}'\n")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
          "-c", "copy", str(out)])


def _concat_clips_xfade(clips: List[Path], durations: List[float], out: Path, fade: float = 0.5):
    if len(clips) == 1:
        _run(["ffmpeg", "-y", "-i", str(clips[0]), "-c", "copy", str(out)])
        return
    # Build filter_complex with xfade chain
    cmd = ["ffmpeg", "-y"]
    for c in clips:
        cmd += ["-i", str(c)]
    parts = []
    prev = "0:v"
    offset = durations[0] - fade
    for i in range(1, len(clips)):
        label = f"v{i}"
        parts.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={fade}:offset={offset:.3f}[{label}]")
        prev = label
        offset += durations[i] - fade
    fc = ";".join(parts)
    cmd += ["-filter_complex", fc, "-map", f"[{prev}]", "-c:v", "libx264", "-r", "24", str(out)]
    _run(cmd)


def _build_narration(shots, tmp: Path, total_dur: float) -> Path:
    out = tmp / "narration.wav"
    wavs = []
    delays = []
    cum = 0.0
    for shot in shots:
        p = NARRATION_DIR / f"{shot.id}.wav"
        if p.exists():
            norm = tmp / f"{shot.id}_n.wav"
            _run(["ffmpeg", "-y", "-i", str(p), "-ar", "44100", "-ac", "2", str(norm)])
            wavs.append(norm)
        else:
            sil = tmp / f"{shot.id}_silence.wav"
            _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                  "-t", str(max(shot.duration_sec, _audio_duration(NARRATION_DIR / f"{shot.id}.wav"))), str(sil)])
            wavs.append(sil)
        delays.append(int(cum * 1000))
        cum += max(shot.duration_sec, _audio_duration(NARRATION_DIR / f"{shot.id}.wav"))
    # Build filter complex
    parts = []
    for i, w in enumerate(wavs):
        parts.append(f"[{i}:a]adelay={delays[i]}|{delays[i]}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(wavs)))
    parts.append(f"{mix}amix=inputs={len(wavs)}:duration=longest:dropout_transition=0[narr]")
    parts.append("[narr]apad[narrp]")
    fc = ";".join(parts)
    cmd = ["ffmpeg", "-y"]
    for w in wavs:
        cmd += ["-i", str(w)]
    cmd += ["-filter_complex", fc, "-map", "[narrp]", "-t", str(total_dur), str(out)]
    _run(cmd)
    return out


def _build_score(sb: Storyboard, tmp: Path, total_dur: float) -> Optional[Path]:
    src = MUSIC_DIR / "score.wav"
    if not src.exists():
        return None
    out = tmp / "score.wav"
    _run(["ffmpeg", "-y", "-i", str(src), "-af", "aresample=44100", "-ac", "2",
          "-t", str(total_dur), str(out)])
    # pad if shorter
    padded = out.with_name(out.name + ".p.wav")
    _run(["ffmpeg", "-y", "-i", str(out), "-af", "apad", "-t", str(total_dur), str(padded)])
    Path(out).unlink(missing_ok=True)
    padded.rename(out)
    return out


def _measure_lufs(src: Path) -> float:
    """Integrated loudness (LUFS) of an audio file."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", "loudnorm=print_format=json",
                        "-f", "null", "-"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    err = p.stderr
    try:
        val = float(json.loads(err[err.rindex("{"): err.rindex("}") + 1])["input_i"])
    except (ValueError, KeyError):
        return -70.0
    return val if val > -70 else -70.0


def _gain_to(src: Path, out: Path, target_lufs: float, limit: bool = True):
    """Apply one constant gain so `src` lands at `target_lufs` (keeps dynamics intact)."""
    gain = target_lufs - _measure_lufs(src)
    af = f"volume={gain:.2f}dB"
    if limit:
        af += ",alimiter=limit=0.89:level=disabled"  # catch peaks instead of clipping (~-1 dBTP)
    _run(["ffmpeg", "-y", "-i", str(src), "-af", af, "-ar", "44100", "-ac", "2", str(out)])


def _write_srt(shots, path: Path):
    def fmt(t):
        h = int(t // 3600); m = int((t % 3600) // 60); s = int(t % 60); ms = int((t - int(t)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines = []
    cum = 0.0
    for i, shot in enumerate(shots, 1):
        text = "\n".join(shot.subtitle_en) if getattr(shot, "subtitle_en", None) else shot.narration_am
        start = cum
        end = cum + max(shot.duration_sec, _audio_duration(NARRATION_DIR / f"{shot.id}.wav"))
        lines.append(f"{i}\n{fmt(start)} --> {fmt(end)}\n{text}\n")
        cum = end
    path.write_text("\n".join(lines), encoding="utf-8")


def run(sb: Optional[Storyboard] = None, force: bool = False):
    if sb is None:
        sb = load_and_validate()
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    total_dur = sum(max(s.duration_sec, _audio_duration(NARRATION_DIR / f"{s.id}.wav")) for s in sb.shots) + sb.end_card.duration_sec

    def _stamp(p: Path):
        return [p.name, p.stat().st_size, int(p.stat().st_mtime)] if p.exists() else None
    inputs = [_stamp(d / f"{s.id}{ext}") for s in sb.shots
              for d, ext in ((SHOTS_DIR, ".mp4"), (KEYFRAMES_DIR, ".png"), (NARRATION_DIR, ".wav"))]
    inputs.append(_stamp(MUSIC_DIR / "score.wav"))
    h = hash_inputs({"storyboard": sb.model_dump(), "ratios": list(RATIOS.keys()), "inputs": inputs})
    # We produce two files; cache check on a marker
    marker = FINAL_DIR / "assemble.done"
    if (not force) and marker.exists() and marker.read_text() == h:
        console.print("[cyan]cached[/cyan] assembly")
        return

    for ratio, (w, hpx) in RATIOS.items():
        console.print(f"[bold]Assembling {ratio} ({w}x{hpx})[/bold]")
        tmp = FINAL_DIR / f".tmp_{ratio.replace(':', 'x')}"
        tmp.mkdir(parents=True, exist_ok=True)
        # 1. normalize shot clips
        clips: List[Path] = []
        for shot in sb.shots:
            out_clip = tmp / f"{shot.id}.mp4"
            shot_clip = SHOTS_DIR / f"{shot.id}.mp4"
            kf = KEYFRAMES_DIR / f"{shot.id}.png"
            narr_p = NARRATION_DIR / f"{shot.id}.wav"
            dur = max(shot.duration_sec, _audio_duration(narr_p))
            if shot_clip.exists():
                _normalize_clip(shot_clip, out_clip, w, hpx, dur)
            elif kf.exists():
                _still_clip(kf, out_clip, w, hpx, dur)
            else:
                console.print(f"[yellow]missing material for {shot.id}[/yellow]")
                continue
            clips.append(out_clip)
        # end card
        ec_png = tmp / "endcard.png"
        _make_endcard_png(ec_png, sb.end_card.title, sb.end_card.ai_disclosure, sb.end_card.background_hex, sb.end_card.text_hex, w, hpx)
        ec_clip = tmp / "endcard.mp4"
        _make_endcard_clip(ec_png, ec_clip, sb.end_card.duration_sec)
        clips.append(ec_clip)
        picture = tmp / "picture.mp4"
        _concat_clips(clips, picture)

        # 2. narration + score
        narration = _build_narration(sb.shots, tmp, total_dur)
        score = _build_score(sb, tmp, total_dur)

        # 3. mix with ducking + loudnorm
        mixed = tmp / "mixed.wav"
        narr_n = tmp / "narration_norm.wav"
        _gain_to(narration, narr_n, VOICE_LUFS)
        if score is not None:
            import math
            score_n = tmp / "score_norm.wav"
            _gain_to(score, score_n, VOICE_LUFS + 20 * math.log10(MUSIC_VOLUME))
            premix = tmp / "premix.wav"
            fc = ("[1:a][0:a]sidechaincompress=threshold=0.02:ratio=4:attack=300:release=1500[ducked];"
                  "[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=0[out]")
            _run(["ffmpeg", "-y", "-i", str(narr_n), "-i", str(score_n),
                  "-filter_complex", fc, "-map", "[out]", str(premix)])
        else:
            premix = narr_n
        _gain_to(premix, mixed, FINAL_LUFS)

        # 4. subtitles
        srt = FINAL_DIR / "subtitles.srt"
        _write_srt(sb.shots, srt)

        # 5. burn subtitles + mux audio
        out_name = "film_9x16.mp4" if ratio == "9:16" else "film_16x9.mp4"
        out_path = FINAL_DIR / out_name
        try:
            _run(["ffmpeg", "-y", "-i", str(picture), "-i", str(mixed),
                  "-vf", f"subtitles={srt}", "-c:v", "libx264", "-c:a", "aac",
                  "-shortest", str(out_path)])
        except subprocess.CalledProcessError:
            console.print("[yellow]subtitle burn failed; muxing without burn-in[/yellow]")
            _run(["ffmpeg", "-y", "-i", str(picture), "-i", str(mixed),
                  "-c:v", "libx264", "-c:a", "aac", "-shortest", str(out_path)])
        console.print(f"[green]wrote[/green] {out_path}")

    marker.write_text(h)
    console.print("[green]assembly complete[/green]")