"""Project model. A project is a JSON file; every pipeline stage reads and writes it."""
from __future__ import annotations
import json, os, time, uuid
from dataclasses import dataclass, field, asdict
from typing import List, Optional


@dataclass
class Scene:
    title: str = ""
    narration: str = ""
    bullets: List[str] = field(default_factory=list)
    style: int = 0                 # palette index
    transition: str = "fade"       # fade | slide | zoom | wipe
    audio_path: str = ""           # narration wav
    duration: float = 0.0          # seconds, from the wav
    image_path: str = ""           # optional background picture (cover-fit, darkened)


@dataclass
class Project:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    idea: str = ""
    lang: str = "en"               # content language: en | ar
    title: str = ""
    tone: str = "informative"
    voice: str = "Kore"
    aspect: str = "16:9"           # 16:9 | 9:16 | 1:1
    scenes: List[Scene] = field(default_factory=list)
    video_path: str = ""
    caption_text: str = ""         # social caption
    hashtags: List[str] = field(default_factory=list)
    logo_path: str = ""            # optional watermark, top corner
    stage: str = "new"             # new | script | voice | video | done
    created: float = field(default_factory=time.time)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)

    @staticmethod
    def load(path: str) -> "Project":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        scenes = [Scene(**s) for s in d.pop("scenes", [])]
        return Project(scenes=scenes, **d)
