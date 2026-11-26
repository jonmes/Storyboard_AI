from __future__ import annotations

from rich.console import Console

from ..common.schema import load_and_validate

console = Console()


def run(storyboard_path=None):
    sb = load_and_validate() if storyboard_path is None else load_and_validate(storyboard_path)
    console.print(f"[green]storyboard valid[/green]: {len(sb.shots)} shots, language={sb.meta.language}")
    return sb