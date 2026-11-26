from pathlib import Path

from pipeline.common.schema import load_and_validate

ROOT = Path(__file__).resolve().parents[1]


def test_storyboard_validates():
    sb = load_and_validate(ROOT / "storyboard.json")
    assert len(sb.shots) >= 6
    assert sb.meta.language.lower().startswith("am")