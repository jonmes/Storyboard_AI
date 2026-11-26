from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class Meta(BaseModel):
    title_am: str
    title_en: str
    language: str = "am-ET"
    target_duration_sec: float = 75.0
    fps: int = 24
    audience: str = ""
    intent: str = ""
    likeness_consent_mode: str = "stylized_fictional_tribute"


class CharacterRef(BaseModel):
    id: str = "mother_v1"
    seed: int = 4201
    description: str = ""
    reference_sheet_prompt: str = ""


class NarrationConfig(BaseModel):
    model: str = "gemini-3.8-flash-tts"
    voice_name: str = "Kore"
    style_instruction: str = ""


class MusicCue(BaseModel):
    id: str
    start_sec: float
    end_sec: float
    purpose: str = ""


class MusicSpec(BaseModel):
    model: str = "ace-step-1.5"
    seed: int = 8801
    duration_sec: float = 78.0
    bpm: int = 72
    key: str = "D minor"
    instrumental: bool = True
    caption: str = ""
    cues: List[MusicCue] = Field(default_factory=list)


class KenBurns(BaseModel):
    mode: str = "zoom_in"
    zoom_end: float = 1.08


class Shot(BaseModel):
    id: str
    shot_type: str = ""
    duration_sec: float
    seed: int = 0
    uses_character: bool = False
    reason: str = ""
    narration_am: str
    subtitle_en: List[str] = Field(default_factory=list)
    image_prompt: str
    video_prompt: str = ""
    ken_burns: KenBurns = Field(default_factory=KenBurns)


class EndCard(BaseModel):
    duration_sec: float = 3.0
    title: str = ""
    ai_disclosure: str = ""
    background_hex: str = "#1B120E"
    text_hex: str = "#F5EAD8"


class Storyboard(BaseModel):
    meta: Meta
    style_block: str
    character_ref: CharacterRef = Field(default_factory=CharacterRef)
    narration_config: NarrationConfig = Field(default_factory=NarrationConfig)
    music: MusicSpec
    shots: List[Shot]
    end_card: EndCard = Field(default_factory=EndCard)