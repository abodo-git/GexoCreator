"""Project model. A project is a JSON file; every pipeline stage reads and writes it."""
from __future__ import annotations
import json, os, time, uuid
from . import atomic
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
    pause: float = 0.0             # extra silent seconds after the narration, before the next scene
    image_path: str = ""           # optional background picture (cover-fit, darkened)
    voice_model: str = ""          # which model actually voiced this line: "" until it is voiced
    draft_narration: str = ""      # the writer's own line, kept when the proofread pass changed it
    silent_reason: str = ""       # set when this line has no words and nothing was voiced for it


@dataclass
class Project:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    idea: str = ""
    lang: str = "en"               # content language: en | ar
    title: str = ""
    title_source: str = ""         # model | scene | idea: where the title came from, so a substitution shows
    stopped: dict = field(default_factory=dict)   # why the last run stopped: kind, sentence, until
    running_since: str = ""       # set when a run starts and cleared when it ends: "" means no run is going
    tone: str = "informative"
    voice: str = "Kore"
    voice_model: str = ""          # the TTS model pinned when the project starts; never substituted per line
    text_model: str = ""           # the writer pinned by a deliberate switch; blank means the app's default
    text_model_used: str = ""      # which model actually wrote this script: "" until a script comes back
    usage: List[dict] = field(default_factory=list)   # measured: model + token counts the API reported
    cost: dict = field(default_factory=dict)          # computed from `usage`, with the date and source
    aspect: str = "16:9"           # 16:9 | 9:16 | 1:1 | 4:5 | 2:3
    scenes: List[Scene] = field(default_factory=list)
    video_path: str = ""
    variants: dict = field(default_factory=dict)   # aspect -> mp4 rendered at that aspect
    caption_text: str = ""         # social caption
    hashtags: List[str] = field(default_factory=list)
    logo_path: str = ""            # optional watermark, top corner
    hook_first: bool = False       # open with a one-line hook
    hook: str = ""                 # the hook line, when there is one
    music: str = "calm"            # calm | upbeat | off
    music_volume: float = 1.0      # multiplies the music level: 0.6 low, 1.0 normal, 1.6 loud
    stage: str = "new"             # new | script | voice | video | done
    proofed: bool = False          # the language pass ran on this script (it runs once)
    backend: str = ""              # which backend made it: gemini (real) | stand-in (offline mock)
    created: float = field(default_factory=time.time)

    def stage_claim(self) -> str:
        """The stage the app may SHOW, which is the stored one only while the disk still supports it.

        Measured 2026-12-12 on the projects screen: a project whose video file had been deleted still read
        "Video ready", and the resume card stayed hidden because the stage said the work was done, so the user
        opened it and there was nothing to watch. A stage is a claim about files, so it is checked against
        them - the stored stage stays as it is, so a re-render or a restore of the file brings the claim back
        without anything having to be repaired by hand.
        """
        if self.stage == "video":
            v = self.video_path
            if not v or not os.path.exists(v):
                return "voice"
        return self.stage

    def video_for(self, aspect: str) -> str:
        """The file to publish at this aspect: a variant when one was rendered, else the main video."""
        v = (self.variants or {}).get(aspect)
        return v if v and os.path.exists(v) else self.video_path

    def save(self, path: str) -> None:
        """Written in one step: this file is the whole script, so a save killed half-way must leave the
        last good copy in place instead of a truncated one that no longer opens."""
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        atomic.write_json(path, asdict(self), indent=2)

    @staticmethod
    def load(path: str) -> "Project":
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        scenes = [Scene(**s) for s in d.pop("scenes", [])]
        return Project(scenes=scenes, **d)
