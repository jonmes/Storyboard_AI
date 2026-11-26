# AI-Content Generation: The Heritage Short

A reproducible, cache-aware pipeline that turns a single `storyboard.json` into a
60-90 s short film delivered in both **9:16** (vertical) and **16:9** (horizontal),
with Amharic narration, English subtitles, an original (synthesised) score ducked
under the voice, and an AI-disclosure end card.

> Current film: **"A Mother's Hands"** - 10 shots, ~90 s, Amharic narration via
> gTTS, FLUX.2 keyframes, Ken-Burns motion, classical-synth score.

## What it does

1. **Validates** `storyboard.json` against `schema/storyboard.schema.json` and the
   pydantic models in `pipeline/common/types.py`.
2. **Generates narration audio** per shot (Amharic TTS), hash-cached.
3. **Generates keyframes** per shot with Cloudflare Workers AI (FLUX.2 klein 4B).
4. **Generates moving shots** from each keyframe (Wan 2.2 if configured, else a
   calm Ken-Burns zoom/pan over the still).
5. **Generates a score** (ACE-Step if configured, else a local classical synth
   fallback, else silence).
6. **Assembles** both aspect ratios with FFmpeg: per-shot normalisation, narration
   timeline, score ducking, loudness normalisation, SRT subtitles, end card.

Every stage is **idempotent and cached**: unchanged inputs are skipped; `--force`
and `--shot` allow selective regeneration. Every model call is appended to
`runs.jsonl`.

## One-command run

```bash
make setup          # install deps with uv
cp .env.example .env  # then fill in keys (see Environment)
make validate       # validate storyboard.json against schema
make film           # run the whole pipeline
```

Equivalent: `uv run python -m pipeline.run all`.

### Selective regeneration

```bash
uv run python -m pipeline.run all --shot shot_03   # only one shot
uv run python -m pipeline.run all --force           # ignore cache
uv run python -m pipeline.run keyframes             # single stage
uv run python -m pipeline.run narration --tts-provider gtts
```

## Architecture

```
storyboard.json  ->  validate  ->  narration  ->  keyframes  ->  shots  ->  music  ->  assemble  ->  film_9x16.mp4 / film_16x9.mp4
   (contract)            |             |               |              |            |              |
                         |             |               |              |            |              +-- FFmpeg: normalize, duck, loudnorm, SRT, end card
                         |             |               |              |            +-- ACE-Step HTTP or classical-synth / silence
                         |             |               |              +-- Wan HTTP or Ken-Burns (zoompan, lanczos)
                         |             |               +-- Cloudflare FLUX.2 (multipart)
                         |             +-- 3-tier TTS: gemini flash -> gemini lite -> gTTS (am)
                         +-- JSON Schema + pydantic
```

### Pipeline graph (Mermaid)

```mermaid
flowchart TD
    SB[("storyboard.json<br/>(contract)")] --> V["Stage 0 - validate<br/>JSON Schema + pydantic"]
    V --> N["Stage 1 - narration<br/>Gemini TTS / gTTS (am)"]
    V --> K["Stage 2 - keyframes<br/>Cloudflare FLUX.2 klein"]
    N --> S["Stage 3 - shots<br/>Wan 2.2 or Ken Burns"]
    K --> S
    V --> M["Stage 4 - music<br/>ACE-Step or classical synth"]
    S --> A["Stage 5 - assemble<br/>FFmpeg"]
    N --> A
    M --> A
    A --> O1["film_9x16.mp4"]
    A --> O2["film_16x9.mp4"]
    A --> SRT["subtitles.srt"]
```

- **Contract**: `storyboard.json` is the single source of truth; validated by
  `schema/storyboard.schema.json` and mirrored by pydantic models in
  `pipeline/common/types.py`.
- **Caching**: each artifact has a sibling `.meta.json` with an `inputHash`;
  `pipeline/common/cache.py` skips regeneration when the hash matches.
  `--force` / `--shot` allow selective regeneration.
- **Logging**: every model call is appended to `runs.jsonl` (model, params, seed,
  latency, cost, status) via `pipeline/common/logging.py`.
- **Failure handling**: retries with backoff (`pipeline/common/retry.py`); per-shot
  isolation; video backend falls back to Ken Burns; music falls back to silence.
- **Backends**:
  - Video: `pipeline/backends/video.py` (Wan HTTP or Ken Burns zoompan)
  - Music: `pipeline/backends/music.py` (ACE-Step HTTP, classical synth, or silence)
  - Narration: 3-tier TTS chain (gemini-3.8-flash-tts -> gemini-3.8-flash-lite-tts ->
    gTTS `am`), hash-cached, 22 s RPM pacing, daily-quota fail-fast.

See `ARCHITECTURE.md` for the full stage contract and data flow.

## Storyboard contract

`storyboard.json` contains: `meta`, `style_block`, `character_ref`,
`narration_config`, `music`, `shots[]`, `end_card`. Each shot carries
`narration_am`, `subtitle_en`, `image_prompt`, `video_prompt`, `ken_burns`
(mode/zoom), `duration_sec`, `seed`. Shot durations are driven by the *actual*
narration audio length at assembly time (`max(planned, audio)`), so audio and
video never desync.

## Backends and fallbacks

| Stage | Primary | Fallback (used in this repo) | Why fallback |
|---|---|---|---|
| Keyframes | Cloudflare FLUX.2 klein 4B | - | configured |
| Shots | Wan 2.2 (HTTP) | Ken Burns (zoompan, <=1.05x, lanczos) | `WAN_ENDPOINT` unset |
| Narration | Gemini TTS (flash -> lite) | gTTS `lang='am'` | Gemini daily quota exhausted |
| Music | ACE-Step 1.5 (HTTP) | classical synth (piano+strings) / silence | `ACESTEP_ENDPOINT` unset |
| Assembly | FFmpeg | - | always local |

The consent gate in `ETHICS.md` forbids real-person likeness/voice without a
recorded consent entry.

## Caching and logging

- Cached artifacts: `outputs/{keyframes,shots,narration,music}/*` plus `.meta.json`.
- `make film` (or `pipeline.run all`) prints a table of **new model calls** this
  run and appends them to `runs.jsonl`.
- `--force` ignores caches; `--shot shot_XX` regenerates one shot end-to-end.

## Cost and performance

All heavy generation runs on **free tiers / local compute**; no money was spent
on this build. Measured from `runs.jsonl`:

| Stage | Model / backend | Successful calls | Total latency | Actual cost | Notes |
|---|---|---:|---:|---:|---|
| narration | gemini-3.8-flash-lite-tts | 36 | ~19.6 min | $0 (free tier) | 25 calls failed with 429 daily-quota; fell back to gTTS |
| narration | gTTS `am` | 25 | ~1.2 min | $0 | local, no quota |
| keyframes | FLUX.2 klein 4B (Cloudflare) | 50 (10 shots x 5 regen) | ~14.1 min | $0 (free tier) | multipart form data |
| shots | Ken Burns (FFmpeg) | 40 + 60 (still) | ~8.6 min | $0 | local |
| music | classical-synth | 6 | ~2.8 min | $0 | local; 1 failed then succeeded |
| music | silent | 1 | <1 s | $0 | fallback |
| assemble | FFmpeg | - | ~2-3 min | $0 | local |
| **Total** | | ~218 model calls | **~46 min** | **$0.00** | |

If the same workload were run on paid tiers, an upper-bound estimate is
**< $1 USD** (Gemini TTS ~ a few cents for ~90 s of audio; Cloudflare FLUX
~ a few cents for 10 images; compute otherwise local). Latency dominates cost
here, not money.

Outputs produced: `film_9x16.mp4` (4.2 MB, 92.0 s) and `film_16x9.mp4`
(2.3 MB). See `COSTS.md` for the per-stage table template and `runs.jsonl`
for the raw log.

## Repository layout

```
.
|-- storyboard.json              # the contract
|-- schema/storyboard.schema.json
|-- pipeline/
|   |-- run.py                   # typer CLI
|   |-- common/                  # config, types, cache, schema, logging, retry
|   |-- backends/                # video, music
|   `-- stages/                  # validate, narration, keyframes, shots, music, assemble
|-- outputs/                     # generated artifacts (gitignored)
|-- runs.jsonl                   # model-call log (gitignored)
|-- showcase/                    # static front-end
|-- tests/                       # test_schema, test_cache
|-- Makefile
`-- docs: README, DESIGN, ARCHITECTURE, EXPERIMENTS, FAILURES, COSTS, ETHICS
```

## Environment

Free tiers: Gemini API (script + TTS), Cloudflare Workers AI (FLUX keyframes),
Kaggle/Colab (optional Wan 2.2 + ACE-Step). Copy `.env.example` -> `.env`:

```
GEMINI_API_KEY=...
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_API_TOKEN=...
# optional GPU endpoints:
WAN_ENDPOINT=...
WAN_API_TOKEN=...
ACESTEP_ENDPOINT=...
ACESTEP_API_TOKEN=...
TTS_PROVIDER=auto          # auto | gemini | gemini-lite | gtts | edge
```

Required system tools: `python 3.11`, `uv`, `ffmpeg`, `ffprobe`.

## Ethics and consent

- No real person's face or voice is used without recorded informed consent
  (record name, date, scope in `ETHICS.md`).
- Licences: Gemini free tier; FLUX.2 klein 4B Apache 2.0; Wan 2.2 Apache 2.0;
  ACE-Step 1.5 MIT; FFmpeg LGPL/GPL.
- AI end card included in the film; platform AI disclosure switched on when posting;
  watermarks/provenance kept intact.
- Qualities described rather than naming a living artist.

## Tests

```bash
uv run pytest -q
```

`tests/test_schema.py` (storyboard validates) and `tests/test_cache.py`
(hash-cache hit/miss).

## Known limits / troubleshooting

- Gemini TTS daily quota: pipeline auto-falls back lite -> gTTS; rerun after reset
  for native Amharic voices.
- Wan 2.2 / ACE-Step endpoints not wired by default -> Ken Burns + classical synth.
- `film_16x9.mp4` may need regeneration if a previous run was interrupted
  (`make film` or `uv run python -m pipeline.run assemble --force`).
- gTTS depends on network; cached WAVs make reruns offline-capable.

## Next moves

1. Fill real Amharic narration if placeholders remain (current storyboard already has Amharic).
2. Wire optional GPU endpoints for real video/music, or drop files into `outputs/`.
3. Complete user tests in `DESIGN.md` and remaining docs.
4. Add a `script` stage to generate `storyboard.json` from a brief.
