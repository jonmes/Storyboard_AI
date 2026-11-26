# Architecture

## Pipeline graph

```mermaid
flowchart TD
    SB[("storyboard.json (contract)")] --> V["validate<br/>JSON Schema + pydantic"]
    V --> N["narration<br/>Gemini TTS -> gTTS (am)"]
    V --> K["keyframes<br/>Cloudflare FLUX.2 klein"]
    N --> S["shots<br/>Wan 2.2 or full-frame still"]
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
4. **shots** (`pipeline/stages/shots.py`): Wan 2.2 HTTP if configured, else a
   static full-frame still of the keyframe (letterboxed, never cropped). Cached by
   the keyframe's *content* hash, so a new keyframe always rebuilds its clip.
5. **music** (`pipeline/stages/music.py`): ACE-Step HTTP if configured, else
   a local classical synth (piano + strings). Length is the film length rounded up
   to 10 s, so a small narration change doesn't force a new score.
6. **assemble** (`pipeline/stages/assemble.py`): normalises clips to both aspect
   ratios, builds narration timeline (durations driven by audio), ducks score,
   (music at 20% of narration level), applies one constant gain to -14 LUFS, burns SRT, adds end card, writes both MP4s.

## Contract

`storyboard.json` validated by `schema/storyboard.schema.json` and mirrored by
pydantic models in `pipeline/common/types.py`. Fields: `meta`, `style_block`,
`character_ref`, `narration_config`, `music`, `shots[]`, `end_card`.

## Caching

Each artifact has a sibling `.meta.json` with `inputHash`. `pipeline/common/cache.py`
skips regeneration when the hash matches. `--force` and `--shot` allow selective
regeneration. Assembly uses a marker file `outputs/final/assemble.done` whose hash
covers the storyboard plus every input file (size + mtime), so it re-cuts whenever
any upstream output changed.

What a typical edit regenerates:

| Edit in storyboard.json | Model calls | Local work |
|---|---|---|
| one `narration_am` line | 1 TTS call for that shot | re-cut (assembly) |
| one `image_prompt` | 1 FLUX call for that shot | that shot's clip + re-cut |
| nothing | 0 | nothing (`Everything was cached`) |

Narration checks the cache across the whole provider chain before calling any
provider, and publishes the cached audio to `<shot>.wav`, so reverting a line
restores the old audio with zero calls.

## Logging

Every model call is appended to `runs.jsonl` (model, params, seed, latency, cost,
status) via `pipeline/common/logging.py`. `pipeline.run all` prints a table of new
calls.

## Failure handling

Retries with backoff (`pipeline/common/retry.py`); per-shot isolation; video
backend falls back to stills; music falls back to the classical synth; narration falls back
through the TTS chain.

## Backends

- Video: `pipeline/backends/video.py` (Wan HTTP or full-frame still)
- Music: `pipeline/backends/music.py` (ACE-Step HTTP, classical synth, or silence)
- Narration: 3-tier TTS chain (gemini-3.8-flash-tts -> gemini-3.8-flash-lite-tts
  -> gTTS `am`), hash-cached, 22 s RPM pacing, daily-quota fail-fast.

## Data flow

- Inputs: `storyboard.json`, `.env`
- Intermediate: `outputs/{keyframes,shots,narration,music}/*`
- Outputs: `outputs/final/film_9x16.mp4`, `film_16x9.mp4`, `subtitles.srt`
- Log: `runs.jsonl`
