"""Local, deterministic classical underscore: soft piano + string ensemble.

Used when no ACE-Step endpoint is configured. Produces a gentle, slow
"storytelling" piece (nocturne-style broken chords, warm string pad and a
sparse top melody) that sits under narration without competing with it.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100

_NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6,
         "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def _midi(name: str) -> int:
    """'D4' -> 62"""
    pitch, octave = name[:-1], int(name[-1])
    return 12 * (octave + 1) + _NOTE[pitch]


def _hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


# --- progression in D minor (relative to tonic; transposed to the requested key) ---
# Each chord: (bass, [voicing...]) as semitone offsets from tonic in octave 3.
_MINOR_PROG = [
    (0,  [0, 7, 12, 15, 19]),     # i    Dm
    (-4, [-4, 3, 8, 12, 15]),     # VI   Bb
    (3,  [3, 10, 15, 19, 22]),    # III  F
    (-2, [-2, 5, 10, 14, 17]),    # VII  C
    (0,  [0, 7, 12, 15, 19]),     # i    Dm
    (5,  [5, 12, 17, 20, 24]),    # iv   Gm
    (-5, [-5, 2, 7, 11, 14]),     # V    A (harmonic minor, C#)
    (0,  [0, 7, 12, 15, 19]),     # i    Dm
]
_MAJOR_PROG = [
    (0,  [0, 7, 12, 16, 19]),     # I
    (-3, [-3, 4, 9, 12, 16]),     # vi
    (5,  [5, 12, 17, 21, 24]),    # IV
    (7,  [7, 14, 19, 23, 26]),    # V
    (0,  [0, 7, 12, 16, 19]),     # I
    (2,  [2, 9, 14, 17, 21]),     # ii
    (7,  [7, 14, 19, 23, 26]),    # V
    (0,  [0, 7, 12, 16, 19]),     # I
]
# Sparse top-line melody: (beat offset within bar, semitones above tonic octave 4)
_MINOR_MEL = [[(0, 7), (2, 5)], [(0, 3), (2, 0)], [(0, -2), (3, 0)], [(0, 2)],
              [(0, 7), (2, 8)], [(0, 10), (2, 8)], [(0, 7), (2, 11)], [(0, 12), (2, 7)]]
_MAJOR_MEL = [[(0, 7), (2, 4)], [(0, 4), (2, 2)], [(0, 0), (3, 2)], [(0, 2)],
              [(0, 7), (2, 9)], [(0, 9), (2, 5)], [(0, 7), (2, 2)], [(0, 4), (2, 0)]]


def _piano(freq: float, dur: float, vel: float) -> np.ndarray:
    n = int((dur + 2.5) * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    B = 0.0002  # slight inharmonicity for a real-piano shimmer
    for k in range(1, 9):
        fk = freq * k * np.sqrt(1 + B * k * k)
        if fk > SR / 2.2:
            break
        amp = vel * (0.9 ** (k - 1)) / k ** 0.8
        decay = 1.2 + 0.9 * k + freq / 400
        out += amp * np.sin(2 * np.pi * fk * t) * np.exp(-decay * t / 3.0)
    attack = np.minimum(1.0, t / 0.004)
    # damper: release after the held duration
    release = np.where(t < dur, 1.0, np.exp(-(t - dur) * 4.0))
    return out * attack * release


def _strings(freq: float, dur: float, vel: float, rng: np.random.Generator) -> np.ndarray:
    n = int((dur + 1.5) * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for detune in (-0.004, 0.0, 0.0045):  # small ensemble chorus
        vib = 1 + 0.0025 * np.sin(2 * np.pi * (5.0 + rng.uniform(-0.4, 0.4)) * t + rng.uniform(0, 6.28))
        phase = 2 * np.pi * freq * (1 + detune) * np.cumsum(vib) / SR
        for k in range(1, 7):  # soft saw-like, rolled off
            out += (vel / 3) * np.sin(k * phase) / (k ** 1.6)
    env = np.minimum(1.0, t / 1.2)  # slow bowed attack
    env *= np.where(t < dur, 1.0, np.exp(-(t - dur) * 2.5))
    return out * env


def _reverb(x: np.ndarray, rng: np.random.Generator, seconds: float = 3.2, wet: float = 0.35) -> np.ndarray:
    """Hall-like convolution reverb from a decaying noise impulse (stereo-decorrelated)."""
    n_ir = int(seconds * SR)
    t = np.arange(n_ir) / SR
    out = np.zeros((x.shape[0] + n_ir - 1, 2))
    for ch in range(2):
        ir = rng.standard_normal(n_ir) * np.exp(-6.9 * t / seconds)
        # darken the tail with a gentle one-pole low-pass in the frequency domain
        ir_f = np.fft.rfft(ir)
        freqs = np.fft.rfftfreq(n_ir, 1 / SR)
        ir = np.fft.irfft(ir_f / (1 + (freqs / 4500) ** 2), n_ir)
        ir /= np.sqrt(np.sum(ir ** 2))
        size = 1 << int(np.ceil(np.log2(x.shape[0] + n_ir)))
        y = np.fft.irfft(np.fft.rfft(x[:, ch], size) * np.fft.rfft(ir, size), size)[: out.shape[0]]
        out[:, ch] = y * wet
    out[: x.shape[0]] += x * (1 - wet)
    return out


def render(duration: float, out: Path, tempo: float | None = 72, key: str | None = "D minor",
           seed: int = 8801) -> Path:
    rng = np.random.default_rng(seed)
    bpm = float(tempo or 66)
    bpm = min(max(bpm, 54), 80)  # keep it unhurried
    beat = 60.0 / bpm
    bar = 4 * beat

    tonic_name, _, mode = (key or "D minor").partition(" ")
    minor = "maj" not in mode.lower()
    try:
        tonic3 = _midi(tonic_name.strip().capitalize() + "3")
    except (KeyError, ValueError):
        tonic3 = _midi("D3")
    if tonic3 > _midi("F#3"):
        tonic3 -= 12  # keep bass register warm
    prog = _MINOR_PROG if minor else _MAJOR_PROG
    mel = _MINOR_MEL if minor else _MAJOR_MEL

    total = int((duration + 4) * SR)
    mix = np.zeros((total, 2))

    def add(sig: np.ndarray, start: float, pan: float):
        i = max(0, int(start * SR))
        if i >= total:
            return
        seg = sig[: total - i]
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        mix[i: i + len(seg), 0] += seg * l
        mix[i: i + len(seg), 1] += seg * r

    n_bars = int(np.ceil(duration / bar)) + 1
    for b in range(n_bars):
        t0 = b * bar
        if t0 > duration:
            break
        bass, voicing = prog[b % len(prog)]
        cycle = b // len(prog)  # 0: piano alone, 1+: strings & melody join
        human = lambda: rng.uniform(-0.012, 0.012)  # noqa: E731

        # Piano left hand: bass note + flowing broken chord in eighths
        add(_piano(_hz(tonic3 + bass - 12), bar * 0.95, 0.30), t0 + human(), -0.3)
        pattern = [1, 2, 3, 4, 3, 2, 1, 2]
        for i, idx in enumerate(pattern):
            note = tonic3 + voicing[idx]
            vel = 0.13 + 0.03 * (i == 0) + rng.uniform(-0.02, 0.02)
            add(_piano(_hz(note), beat * 1.6, vel), t0 + i * beat / 2 + human(), -0.1 + 0.05 * idx)

        # String pad enters on the second pass
        if cycle >= 1:
            sv = 0.045 if cycle == 1 else 0.06
            for j, idx in enumerate((0, 2, 3, 4)):
                add(_strings(_hz(tonic3 + voicing[idx] - (12 if idx == 0 else 0)), bar, sv, rng),
                    t0, [-0.6, -0.2, 0.25, 0.6][j])

        # Sparse right-hand melody from the second pass on
        if cycle >= 1:
            for off, semi in mel[b % len(mel)]:
                add(_piano(_hz(tonic3 + 12 + semi), beat * 1.8, 0.16), t0 + off * beat + human(), 0.2)

    # Final tonic chord to resolve
    end_t = n_bars * bar
    if end_t < duration + 1:
        for idx in range(5):
            add(_piano(_hz(tonic3 + prog[0][1][idx]), 3.0, 0.12), end_t, -0.2 + 0.1 * idx)

    mix = _reverb(mix, rng)[: int(duration * SR)]

    # Gentle fade in/out
    n = mix.shape[0]
    fi, fo = int(1.5 * SR), int(min(5.0, duration / 4) * SR)
    env = np.ones(n)
    env[:fi] = np.linspace(0, 1, fi)
    env[n - fo:] = np.linspace(1, 0, fo) ** 2
    mix *= env[:, None]

    # Normalize to a modest bed level (about -12 dBFS peak)
    peak = np.max(np.abs(mix)) or 1.0
    mix = mix / peak * 0.25

    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out
