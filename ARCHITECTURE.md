# Architecture

## Stages
validate -> narration -> keyframes -> shots -> music -> assemble

## Contract
`storyboard.json` validated by `schema/storyboard.schema.json` and mirrored by pydantic models in `pipeline/common/types.py`.

## Caching
Each artifact has a sibling `.meta.json` with `inputHash`. `pipeline/common/cache.py` skips regeneration when the hash matches. `--force` and `--shot` allow selective regeneration.

## Logging
Every model call is appended to `runs.jsonl` (model, params, seed, latency, cost, status) via `pipeline/common/logging.py`.

## Failure handling
Retries with backoff (`pipeline/common/retry.py`); per-shot isolation; video backend falls back to Ken Burns; music falls back to silence.

## Backends
- Video: `pipeline/backends/video.py` (Wan HTTP or Ken Burns)
- Music: `pipeline/backends/music.py` (ACE-Step HTTP or local classical synth fallback)
- Narration: 3-tier TTS chain (gemini-3.8-flash-tts -> gemini-3.8-flash-lite-tts -> edge-tts), hash-cached, 22s RPM pacing, daily-quota fail-fast.