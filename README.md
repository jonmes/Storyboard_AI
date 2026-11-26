# AI-Content Generation: The Heritage Short

A pipeline that turns `storyboard.json` into a 60-90s short film: keyframes, moving shots,
narration, an original score, and a finished edit in both 9:16 and 16:9.

## One-command run

```bash
make setup          # install deps with uv
cp .env.example .env  # then fill in keys
make validate       # validate storyboard.json against schema
make film           # run the whole pipeline
```

Equivalent: `uv run python -m pipeline.run all`.

## Selective regeneration

```bash
uv run python -m pipeline.run all --shot shot_03   # only one shot
uv run python -m pipeline.run all --force           # ignore cache
uv run python -m pipeline.run keyframes             # single stage
```

## Repository layout

See `ARCHITECTURE.md`. The contract between every stage is `storyboard.json`
(validated by `schema/storyboard.schema.json`).

## Environment

Free tiers: Gemini API (script + TTS), Cloudflare Workers AI (FLUX keyframes),
Kaggle/Colab (Wan 2.2 + ACE-Step). See `COSTS.md`.