from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from .common.config import RUNS_LOG
from .common.schema import load_and_validate
from .stages import assemble as assemble_mod
from .stages import keyframes as keyframes_mod
from .stages import music as music_mod
from .stages import narration as narration_mod
from .stages import shots as shots_mod
from .stages import validate as validate_mod

app = typer.Typer(help="AI-content-generation pipeline")


def _sb(path: Optional[Path]):
    return load_and_validate(path) if path else load_and_validate()


@app.command()
def validate(storyboard: Optional[Path] = typer.Option(None, "--storyboard")):
    validate_mod.run(storyboard)


@app.command()
def keyframes(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
              shot: Optional[str] = typer.Option(None, "--shot"),
              force: bool = typer.Option(False, "--force")):
    sb = _sb(storyboard)
    keyframes_mod.run(sb, shot_id=shot, force=force)


@app.command()
def shots(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
         shot: Optional[str] = typer.Option(None, "--shot"),
         force: bool = typer.Option(False, "--force")):
    sb = _sb(storyboard)
    shots_mod.run(sb, shot_id=shot, force=force)


@app.command()
def narration(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
              shot: Optional[str] = typer.Option(None, "--shot"),
              force: bool = typer.Option(False, "--force"),
              tts_provider: Optional[str] = typer.Option(None, "--tts-provider")):
    sb = _sb(storyboard)
    narration_mod.run(sb, shot_id=shot, force=force, tts_provider=tts_provider)


@app.command()
def music(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
         force: bool = typer.Option(False, "--force")):
    sb = _sb(storyboard)
    music_mod.run(sb, force=force)


@app.command()
def assemble(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
             force: bool = typer.Option(False, "--force")):
    sb = _sb(storyboard)
    assemble_mod.run(sb, force=force)


@app.command()
def all(storyboard: Optional[Path] = typer.Option(None, "--storyboard"),
        shot: Optional[str] = typer.Option(None, "--shot"),
        force: bool = typer.Option(False, "--force"),
        tts_provider: Optional[str] = typer.Option(None, "--tts-provider")):
    sb = validate_mod.run(storyboard)
    log_start = _log_lines()
    narration_mod.run(sb, shot_id=shot, force=force, tts_provider=tts_provider)
    keyframes_mod.run(sb, shot_id=shot, force=force)
    shots_mod.run(sb, shot_id=shot, force=force)
    music_mod.run(sb, force=force)
    assemble_mod.run(sb, force=force)
    _report_new_calls(log_start)


def _log_lines() -> int:
    if not RUNS_LOG.exists():
        return 0
    with open(RUNS_LOG, encoding="utf-8") as f:
        return sum(1 for _ in f)


def _report_new_calls(start: int) -> None:
    """Print the model calls this run made (the new lines in runs.jsonl)."""
    import json
    from rich.console import Console
    from rich.table import Table

    console = Console()
    new = []
    if RUNS_LOG.exists():
        with open(RUNS_LOG, encoding="utf-8") as f:
            new = [json.loads(l) for i, l in enumerate(f) if i >= start and l.strip()]
    if not new:
        console.print("[bold green]Everything was cached: 0 new model calls.[/bold green]")
        return
    table = Table(title=f"New model calls this run ({len(new)}), appended to runs.jsonl")
    for col in ("stage", "shot", "model", "latency", "status"):
        table.add_column(col)
    for r in new:
        lat = r.get("latency_s", (r.get("latency_ms") or 0) / 1000)
        table.add_row(str(r.get("stage")), str(r.get("shot") or "-"), str(r.get("model")),
                      f"{lat:.1f}s", str(r.get("status")))
    console.print(table)


if __name__ == "__main__":
    app()