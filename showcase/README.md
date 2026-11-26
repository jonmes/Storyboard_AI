# Showcase

Static homepage for the film. It has no build step: at load time it reads
`../storyboard.json`, `../runs.jsonl` and `../outputs/`, so it always reflects the latest run.

It shows:
- both cuts (9:16 primary, 16:9), with download links
- audience, intent, visual style and the recurring cast
- a timeline of shots against the music cues
- one card per shot: keyframe (hover plays the shot clip), Amharic narration,
  English subtitle, the reason for the shot, prompts, a narration player and a
  "Play in film" jump
- the score and the mix levels
- the five pipeline stages, with call counts and latency computed from `runs.jsonl`
- a filterable run log
- consent, AI labelling (end card preview), licences and links to every doc

Local preview (serve the **repo root** so the page can reach the outputs):
```bash
python -m http.server 8080
# open http://localhost:8080/showcase/
```

Deploying to a Hugging Face static Space: upload `showcase/`, `storyboard.json`, `runs.jsonl`
and `outputs/` (at least `final/`, `keyframes/`, `narration/`, `shots/`, `music/`), keeping the same layout.
