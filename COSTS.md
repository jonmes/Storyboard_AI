# Costs

Measured from `runs.jsonl` for the current "A Mother's Hands" build (10 shots,
~90 s). All generation ran on free tiers / local compute: **actual spend $0.00**.

## Measured latency

| Stage | Model / backend | Successful calls | Total latency | Actual cost |
|---|---|---:|---:|---:|
| narration | gemini-3.8-flash-lite-tts | 36 | ~19.6 min | $0 (free tier) |
| narration | gTTS `am` | 25 | ~1.2 min | $0 |
| keyframes | FLUX.2 klein 4B (Cloudflare) | 50 | ~14.1 min | $0 (free tier) |
| shots | Ken Burns (FFmpeg) | 40 | ~4.4 min | $0 |
| shots | still-image fallback (FFmpeg) | 60 | ~4.2 min | $0 |
| music | classical-synth | 6 | ~2.8 min | $0 |
| music | silent | 1 | <1 s | $0 |
| assemble | FFmpeg | - | ~2-3 min | $0 |
| **Total** | | ~218 calls | **~46 min** | **$0.00** |

## Failures logged

- Gemini TTS: 25 calls returned `429 RESOURCE_EXHAUSTED` (daily quota); each
  retried with 22 s RPM pacing then fell back to gTTS.
- Classical synth: 1 failed (`operands could not be broadcast...`), then succeeded.
- Stale 16:9 output possible if an assembly run was interrupted.

## Paid-tier upper bound (estimate)

If the same workload ran on paid tiers: **< $1 USD** total
(Gemini TTS ~ a few cents for ~90 s of audio; Cloudflare FLUX ~ a few cents for
10 images; all compute otherwise local). Latency, not money, is the binding cost.

## Regenerating cost data

`pipeline.run all` appends every model call to `runs.jsonl`. Re-run the
aggregation over `runs.jsonl` to refresh.
