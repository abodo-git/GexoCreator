"""Scene timing and the cut between scenes, measured on frames decoded from a real mp4.

Two scenes with different palettes: the palette of the decoded frame says which scene is on screen, so the
cut can be located in time and compared with what the timing settings say."""
import subprocess
import numpy as np
import pytest

from gexocreator.core.gemini import MockBackend
from gexocreator.core.project import Project, Scene
from gexocreator.video import render
from gexocreator.video.render import PALETTES, TRANS, scene_len


def _frame_at(path, t, w=720, h=1280):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(int)


def _which_scene(frame, styles):
    """Nearest palette by the background gradient in the lower-left area (clear of text and motifs)."""
    patch = frame[1180:1260, 10:60].reshape(-1, 3).mean(axis=0)
    return int(np.argmin([np.abs(patch - np.array(PALETTES[s][1])).sum() for s in styles]))


def _video(tmp_path, name, pause, transition="fade"):
    b = MockBackend()
    scenes = []
    for i, style in enumerate((0, 2)):
        sc = Scene(title=f"S{i}", narration="Two words" if i else "Three short words", bullets=["a"], style=style, transition=transition)
        sc.audio_path = str(tmp_path / f"{name}{i}.wav")
        sc.duration = b.tts(sc.narration, "Kore", sc.audio_path)
        scenes.append(sc)
    scenes[0].pause = pause
    p = Project(scenes=scenes, aspect="9:16", music="off")
    out = str(tmp_path / f"{name}.mp4")
    render.render_video(p, out, workers=1)
    return p, out


def _duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                capture_output=True, text=True, check=True).stdout)


@pytest.fixture(scope="module")
def videos(tmp_path_factory, request):
    import os
    os.environ["GEXO_X264_PRESET"] = "ultrafast"
    d = tmp_path_factory.mktemp("timing")
    return {"plain": _video(d, "plain", 0.0), "paused": _video(d, "paused", 2.0)}


def test_the_cut_lands_where_the_scene_lengths_say_and_a_pause_moves_it(videos):
    for name, (p, path) in videos.items():
        cut = scene_len(p.scenes[0])
        before = _which_scene(_frame_at(path, cut - 0.25), (0, 2))
        after = _which_scene(_frame_at(path, cut + TRANS + 0.25), (0, 2))
        assert (before, after) == (0, 1), f"{name}: scene on screen 0.25s before the cut is {before}, 0.25s after the transition is {after} (cut at {cut:.2f}s)"
    plain, paused = videos["plain"][0], videos["paused"][0]
    assert abs(scene_len(paused.scenes[0]) - scene_len(plain.scenes[0]) - 2.0) < 1e-6
    # with the pause, the moment where the plain video had already cut is still scene 0
    t = scene_len(plain.scenes[0]) + TRANS + 0.25
    assert _which_scene(_frame_at(videos["paused"][1], t), (0, 2)) == 0, "the 2 s pause did not hold scene 0 on screen"


def test_total_video_length_includes_the_pause(videos):
    for name, (p, path) in videos.items():
        want = sum(scene_len(s) for s in p.scenes) + 1.0
        got = _duration(path)
        assert abs(got - want) < 0.25, f"{name}: video is {got:.2f}s, the scene lengths add up to {want:.2f}s"
    assert abs(_duration(videos["paused"][1]) - _duration(videos["plain"][1]) - 2.0) < 0.25


def test_the_pause_is_silent(videos):
    p, path = videos["paused"]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "24000", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    sr = 24000
    s0 = p.scenes[0]
    a = int((render.LEAD + s0.duration + 0.4) * sr)           # after the narration and the tail's start
    b = int((scene_len(s0) + 0.0) * sr) - int(0.3 * sr)         # before the next scene's whoosh (0.1 s ahead of the cut)
    quiet = np.sqrt(np.mean(x[a:b] ** 2))
    assert b - a > sr, "no pause window to measure"
    assert quiet < 0.01, f"the pause window is not silent: RMS {quiet:.4f}"


def test_scene_len_clamps_and_old_projects_default_to_no_pause():
    assert scene_len(Scene(duration=3.0)) == 3.0 + render.LEAD + render.TAIL
    assert scene_len(Scene(duration=3.0, pause=-5)) == scene_len(Scene(duration=3.0))
    assert scene_len(Scene(duration=3.0, pause=99)) == scene_len(Scene(duration=3.0)) + 10
    assert Scene(**{"title": "x"}).pause == 0.0
