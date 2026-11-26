from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class KeyframeSpec(BaseModel):
    prompt: str
    negative: Optional[str] = None
    seed: Optional[int] = None
    referenceImages: List[str] = Field(default_factory=list)


class MotionSpec(BaseModel):
    prompt: str = ""
    duration: float = 5.0


class NarrationSpec(BaseModel):
    text: str
    voice: str = "default"
    style: str = "calm, warm, unhurried"


class Shot(BaseModel):
    id: str
    reason: str
    duration: float
    shotType: str
    keyframe: KeyframeSpec
    motion: MotionSpec = Field(default_factory=MotionSpec)
    narration: NarrationSpec
    subtitle: Optional[str] = None


class CharacterSheet(BaseModel):
    description: str = ""
    referenceImage: Optional[str] = None


class MusicSpec(BaseModel):
    caption: str
    duration: float = 60.0
    tempo: Optional[int] = None
    key: Optional[str] = None
    lyrics: Optional[str] = None
    instrumental: bool = True


class AssemblySpec(BaseModel):
    loudnessTarget: float = -14.0
    truePeak: float = -1.0
    endCardText: str = "Made with AI"
    endCardSeconds: float = 3.0


class Storyboard(BaseModel):
    title: str
    language: str = "am"
    audience: str
    intent: str
    styleBlock: str
    characterSheet: Optional[CharacterSheet] = None
    shots: List[Shot]
    music: MusicSpec
    assembly: AssemblySpec = Field(default_factory=AssemblySpec)