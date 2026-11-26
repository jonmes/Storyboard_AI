from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

STORYBOARD = ROOT / "storyboard.json"
SCHEMA = ROOT / "schema" / "storyboard.schema.json"
OUTPUTS = ROOT / "outputs"
RUNS_LOG = ROOT / "runs.jsonl"
REFERENCE = ROOT / "reference"

KEYFRAMES_DIR = OUTPUTS / "keyframes"
SHOTS_DIR = OUTPUTS / "shots"
NARRATION_DIR = OUTPUTS / "narration"
MUSIC_DIR = OUTPUTS / "music"
FINAL_DIR = OUTPUTS / "final"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "")
WAN_ENDPOINT = os.getenv("WAN_ENDPOINT", "")
WAN_API_TOKEN = os.getenv("WAN_API_TOKEN", "")
ACESTEP_ENDPOINT = os.getenv("ACESTEP_ENDPOINT", "")
ACESTEP_API_TOKEN = os.getenv("ACESTEP_API_TOKEN", "")
DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "am")
TEXT_MODEL = os.getenv("TEXT_MODEL", "gemini-3.5-flash-lite")
EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "am-ET-MekdesNeural")
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "auto")