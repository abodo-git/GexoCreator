"""Pipeline: idea -> script -> voice -> video. Each stage is resumable and saves the project."""
from __future__ import annotations
import os
from .project import Project, Scene
from .gemini import GeminiBackend, MockBackend
from . import config

TRANSITIONS = ["fade", "slide", "zoom", "wipe", "fade"]


def get_backend(demo: bool = False):
    key = config.get_secret("gemini_key")
    if demo or not key:
        return MockBackend()
    s = config.load_settings()
    return GeminiBackend(key, s.get("text_model", "gemini-2.5-flash"), s.get("tts_model", "gemini-2.5-flash-preview-tts"))


def stage_script(p: Project, backend, n_scenes=5) -> Project:
    d = backend.script(p.idea, p.lang, p.tone, n_scenes)
    p.title = d.get("title") or p.idea
    p.caption_text = d.get("caption", "")
    p.hashtags = list(d.get("hashtags", []))
    p.scenes = [Scene(title=s.get("title", ""), narration=s.get("narration", ""), bullets=list(s.get("bullets", []))[:3],
                      style=i % 5, transition=TRANSITIONS[i % len(TRANSITIONS)]) for i, s in enumerate(d["scenes"])]
    p.stage = "script"
    return p


def stage_voice(p: Project, backend, workdir: str, progress=None) -> Project:
    os.makedirs(workdir, exist_ok=True)
    for i, sc in enumerate(p.scenes):
        out = os.path.join(workdir, f"{p.id}_scene{i}.wav")
        sc.duration = backend.tts(sc.narration, p.voice, out)
        sc.audio_path = out
        if progress:
            progress((i + 1) / len(p.scenes))
    p.stage = "voice"
    return p


def stage_video(p: Project, workdir: str, progress=None) -> Project:
    from ..video.render import render_video
    out = os.path.join(workdir, f"{p.id}.mp4")
    p.video_path = render_video(p, out, progress)
    p.stage = "video"
    return p


def run_all(p: Project, workdir: str, demo=False, progress=None) -> Project:
    """progress(step_name, fraction)"""
    b = get_backend(demo)
    pr = (lambda step: (lambda f: progress and progress(step, f)))
    if progress: progress("script", 0)
    stage_script(p, b)
    stage_voice(p, b, workdir, pr("voice"))
    stage_video(p, workdir, pr("video"))
    p.save(os.path.join(workdir, f"{p.id}.json"))
    return p
