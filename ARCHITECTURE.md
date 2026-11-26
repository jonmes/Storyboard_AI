# Architecture

## Pipeline graph

```mermaid
flowchart TD
    SB[("storyboard.json (contract)")] --> V["validate<br/>JSON Schema + pydantic"]
    V --> N["narration<br/>Gemini TTS -> gTTS (am)"]
    V --> K["keyframes<br/>Cloudflare FLUX.2 klein"]
    N --> S["shots<br/>Wan 2.2 or Ken Burns"]
    K --> S
    V --> M["music<br/>ACE-Step or classical synth"]
    S --> A["assemble<br/>FFmpeg"]
    N --> A
    M --> A
    A --> O1["film_9x16.mp4"]
    A --> O2["film_16x9.mp4"]
    A --> SRT["subtitles.srt"]
```

## Stages

`validate -> narration -> keyframes -> shots -> music -> assemble`

1. **validate** (`pipeline/stages/validate.py`): loads `storyboard.json`, validates
   against `schema/storyboard.schema.json` and pydantic models.
2. **narration** (`pipeline/stages/narration.py`): per-shot Amharic TTS with a
   3-tier fallback chain (gemini flash -> gemini lite -> gTTS `am`), hash-cached,
   22 s RPM pacing, daily-quota fail-fast.
3. **keyframes** (`pipeline/stages/keyframes.py`): FLUX.2 klein 4B via multipart
   form data, one PNG per shot, hash-cached by prompt+seed.
4. **shots** (`pipeline/stages/shots.py`): Wan 2.2 HTTP if configured, else
   Ken-Burns zoom/pan over the keyframe (calm <=1.05x, lanczos).
5. **music** (`pipeline/stages/music.py`): ACE-Step HTTP if configured, else
   classical synth, else silence.
6. **assemble** (`pipeline/stages/assemble.py`): normalises clips to both aspect
   ratios, builds narration timeline (durations driven by audio), ducks score,
   loudness-normalises, burns SRT, adds end card, writes both MP4s.

## Contract

`storyboard.json` validated by `schema/storyboard.schema.json` and mirrored by
pydantic models in `pipeline/common/types.py`. Fields: `meta`, `style_block`,
`character_ref`, `narration_config`, `music`, `shots[]`, `end_card`.

## Caching

Each artifact has a sibling `.meta.json` with `inputHash`. `pipeline/common/cache.py`
skips regeneration when the hash matches. `--force` and `--shot` allow selective
regeneration. Assembly uses a marker file `outputs/final/assemble.done`.

## Logging

Every model call is appended to `runs.jsonl` (model, params, seed, latency, cost,
status) via `pipeline/common/logging.py`. `pipeline.run all` prints a table of new
calls.

## Failure handling

Retries with backoff (`pipeline/common/retry.py`); per-shot isolation; video
backend falls back to Ken Burns; music falls back to silence; narration falls back
through the TTS chain.

## Backends

- Video: `pipeline/backends/video.py` (Wan HTTP or Ken Burns)
- Music: `pipeline/backends/music.py` (ACE-Step HTTP, classical synth, or silence)
- Narration: 3-tier TTS chain (gemini-3.8-flash-tts -> gemini-3.8-flash-lite-tts
  -> gTTS `am`), hash-cached, 22 s RPM pacing, daily-quota fail-fast.

## Data flow

- Inputs: `storyboard.json`, `.env`
- Intermediate: `outputs/{keyframes,shots,narration,music}/*`
- Outputs: `outputs/final/film_9x16.mp4`, `film_16x9.mp4`, `subtitles.srt`
- Log: `runs.jsonl`
