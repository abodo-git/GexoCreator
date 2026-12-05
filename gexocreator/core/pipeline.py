"""Pipeline: idea -> script -> voice -> video. Each stage is resumable and saves the project."""
from __future__ import annotations
import hashlib, os, shutil, wave
from .project import Project, Scene
from .gemini import GeminiBackend, MockBackend
from . import config

TRANSITIONS = ["fade", "slide", "zoom", "wipe", "fade"]
CACHE = "voice-cache"


class MissingKey(RuntimeError):
    """A real run was asked for and there is no Gemini key. Never fake the video instead."""


def backend_tag(backend) -> str:
    """Which backend produced a project. Written by the stage that used it, so a stand-in render can
    never be mistaken for real Gemini output on the project screen or in an export pack."""
    return "stand-in" if isinstance(backend, MockBackend) else "gemini"


def get_backend(demo: bool = False):
    key = config.get_secret("gemini_key")
    if demo:
        return MockBackend()
    if not key:
        # used to fall back to the mock: the user got a silent stand-in video and no idea why
        raise MissingKey("missing API key")
    s = config.load_settings()
    return GeminiBackend(key, s.get("text_model", ""), s.get("tts_model", ""))


def stage_script(p: Project, backend, n_scenes=5) -> Project:
    p.backend = backend_tag(backend)
    d = backend.script(p.idea, p.lang, p.tone, n_scenes)
    p.title = d.get("title") or p.idea
    p.caption_text = d.get("caption", "")
    p.hashtags = ["#" + h.strip().lstrip("#").replace(" ", "_") for h in d.get("hashtags", []) if h and h.strip()]
    p.scenes = [Scene(title=s.get("title", ""), narration=s.get("narration", ""), bullets=list(s.get("bullets", []))[:3],
                      style=i % 5, transition=TRANSITIONS[i % len(TRANSITIONS)]) for i, s in enumerate(d["scenes"])]
    p.stage = "script"
    return p


def wav_duration(path: str) -> float:
    with wave.open(path) as w:
        return w.getnframes() / float(w.getframerate())


def stage_voice(p: Project, backend, workdir: str, progress=None, cache_dir: str = "", save=None) -> Project:
    """Narrate every scene. With a cache_dir the audio is keyed by the backend, the voice and the exact
    narration text, so a re-render re-voices only the scenes whose text changed and reuses the rest -
    new text must never be played over the old recording."""
    os.makedirs(workdir, exist_ok=True)
    p.backend = backend_tag(backend)
    tag = f"{type(backend).__name__}:{getattr(backend, 'model', '')}:{p.voice}"
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
    for i, sc in enumerate(p.scenes):
        out = os.path.join(workdir, f"{p.id}_scene{i}.wav")
        key = os.path.join(cache_dir, hashlib.sha1(f"{tag}|{sc.narration}".encode()).hexdigest() + ".wav") if cache_dir else ""
        if key and os.path.exists(key):
            shutil.copyfile(key, out)
            sc.duration = wav_duration(out)
        else:
            sc.duration = backend.tts(sc.narration, p.voice, out)
            if key:
                shutil.copyfile(out, key)
        sc.audio_path = out
        if save:
            save()          # a run closed mid-way keeps the scenes it already voiced
        if progress:
            progress((i + 1) / len(p.scenes))
    p.stage = "voice"
    return p


def _cover(p: Project, video_path: str) -> None:
    """A cover still beside the video. A failure here must not lose the video it belongs to."""
    try:
        from ..video.cover import render_cover, cover_path
        render_cover(p, cover_path(video_path))
    except Exception:
        pass


def stage_video(p: Project, workdir: str, progress=None) -> Project:
    from ..video.render import render_video
    out = os.path.join(workdir, f"{p.id}.mp4")
    p.video_path = render_video(p, out, progress)
    _cover(p, p.video_path)
    p.stage = "video"
    return p


def render_variant(p: Project, aspect: str, workdir: str, progress=None) -> str:
    """Render the same scenes at another aspect, to its own file.

    Scene audio is per scene and does not depend on the frame size, so nothing is re-voiced:
    the words, the timing and the edits stay exactly as the user left them."""
    import copy
    from ..video.render import render_video
    if aspect == p.aspect:
        raise ValueError("that is the aspect this video already has")
    v = copy.deepcopy(p)
    v.aspect = aspect
    out = os.path.join(workdir, f"{p.id}.{aspect.replace(':', 'x')}.mp4")
    v.video_path = render_video(v, out, progress)
    _cover(v, v.video_path)
    return v.video_path


def run_all(p: Project, workdir: str, demo=False, progress=None, n_scenes=5, cache_dir="") -> Project:
    """progress(step_name, fraction). Resumable: the stage the project reached is skipped, and voice
    comes back from cache_dir, so a retry after a failure or a restart does not start over."""
    b = get_backend(demo)
    pr = (lambda step: (lambda f: progress and progress(step, f)))
    if progress: progress("script", 0)
    save = lambda: p.save(os.path.join(workdir, f"{p.id}.json"))
    if p.stage == "new":
        stage_script(p, b, n_scenes); save()
    if p.stage == "script":
        stage_voice(p, b, workdir, pr("voice"), cache_dir=cache_dir or os.path.join(workdir, CACHE), save=save)
        save()
    stage_video(p, workdir, pr("video"))
    p.save(os.path.join(workdir, f"{p.id}.json"))
    return p
