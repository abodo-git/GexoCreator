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


def _video(tmp_path, name, pause, transition="fade", last_pause=0.0, music="off"):
    b = MockBackend()
    scenes = []
    for i, style in enumerate((0, 2)):
        sc = Scene(title=f"S{i}", narration="Two words" if i else "Three short words", bullets=["a"], style=style, transition=transition)
        sc.audio_path = str(tmp_path / f"{name}{i}.wav")
        sc.duration = b.tts(sc.narration, "Kore", sc.audio_path)
        scenes.append(sc)
    scenes[0].pause = pause
    scenes[1].pause = last_pause
    p = Project(scenes=scenes, aspect="9:16", music=music)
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


def test_the_crossfade_follows_the_easing_curve_between_the_two_scenes(videos):
    """Alpha of the mix, read off a background patch of decoded frames: 0 at the start of the transition,
    1 at its end, in between on render.ease (smooth), not a jump and not a straight line."""
    p, path = videos["plain"]
    cut = scene_len(p.scenes[0])
    A = _patch(_frame_at(path, cut - 0.15))
    B = _patch(_frame_at(path, cut + TRANS + 0.15))
    d = B - A
    assert np.abs(d).sum() > 30, "the two scenes' backgrounds are too alike to measure a crossfade"
    got, want = [], []
    for k in range(1, 6):
        x = k / 6
        f = _patch(_frame_at(path, cut + x * TRANS))
        got.append(float(np.dot(f - A, d) / np.dot(d, d)))
        want.append(render.ease(x))
    assert all(b >= a - 0.05 for a, b in zip(got, got[1:])), f"the mix goes backwards: {np.round(got, 2)}"
    assert max(abs(g - w) for g, w in zip(got, want)) < 0.2, f"mix {np.round(got, 2)} against the ease curve {np.round(want, 2)}"
    assert 0.3 < got[0] < 0.6 and got[-1] > 0.85, f"mix {np.round(got, 2)}: the fade does not run from scene 0 to scene 1"


def _patch(frame):
    return frame[1180:1260, 10:60].reshape(-1, 3).mean(axis=0)


def test_with_music_on_the_pause_brings_the_bed_back_up(tmp_path):
    from gexocreator.video import sfx
    b = MockBackend()
    scenes = []
    for i in range(2):
        sc = Scene(narration="Three short words", style=i)
        sc.audio_path = str(tmp_path / f"m{i}.wav")
        sc.duration = b.tts(sc.narration, "Kore", sc.audio_path)
        scenes.append(sc)
    scenes[0].pause = 2.0
    durs = [scene_len(s) for s in scenes]
    mixes = {}
    for mood in ("calm", "off"):
        out = str(tmp_path / f"mix_{mood}.wav")
        render.build_audio(Project(scenes=scenes, music=mood), durs, out)
        mixes[mood] = render.read_wav(out)
    n = min(len(mixes["calm"]), len(mixes["off"]))
    bed = mixes["calm"][:n] - mixes["off"][:n]
    raw = sfx.music_bed(sum(durs) + 1.0, "calm")[:n]
    bed = bed[:len(raw)]; raw = raw[:len(bed)]

    def gain(a, b_):
        a, b_ = int(a * sfx.SR), int(b_ * sfx.SR)
        return float(np.dot(bed[a:b_], raw[a:b_]) / np.dot(raw[a:b_], raw[a:b_]))
    s0 = scenes[0]
    under = gain(render.LEAD + 0.3, render.LEAD + s0.duration - 0.3)
    paused = gain(render.LEAD + s0.duration + 0.5, durs[0] - 0.5)     # inside the 2 s pause
    assert abs(under - render.DUCK) < 0.08, f"gain under narration {under:.2f}, expected {render.DUCK}"
    assert paused > 0.85, f"during the pause the bed is at {paused:.2f} of full level; it should come back up"


def test_a_pause_on_the_last_scene_holds_it_and_lengthens_the_video(tmp_path_factory):
    import os
    os.environ["GEXO_X264_PRESET"] = "ultrafast"
    d = tmp_path_factory.mktemp("lastpause")
    p, path = _video(d, "last", 0.0, last_pause=2.0)
    want = sum(scene_len(s) for s in p.scenes) + 1.0
    got = _duration(path)
    assert abs(got - want) < 0.25, f"video is {got:.2f}s, scene lengths add up to {want:.2f}s"
    end = scene_len(p.scenes[0]) + scene_len(p.scenes[1])
    assert _which_scene(_frame_at(path, end - 0.3), (0, 2)) == 1, "the last scene is not on screen during its own pause"
    assert _which_scene(_frame_at(path, end - 1.6), (0, 2)) == 1, "the last scene is not held through the pause"


def test_a_transition_never_shows_two_scenes_of_text_at_once():
    """Two titles sat in the same place at half opacity for most of every cut. Now exactly one scene's words
    are at full strength at every point in the transition: the outgoing words hold full until the midpoint,
    then cut, and the incoming words appear at it. Opacity is measured against each scene's own base, so a
    blend that dilutes both words to half fails this instead of slipping under an absolute threshold."""
    from dataclasses import asdict
    from gexocreator.core.project import Project, Scene
    from gexocreator.video import render
    from PIL import Image
    proj = Project(lang="ar", aspect="9:16", scenes=[Scene(title="\u0642\u0644\u0644 \u0627\u0644\u0623\u062f\u0648\u0627\u062a", narration="\u0646\u0635 \u0623\u0648\u0644", style=0),
                                                     Scene(title="\u0627\u0646\u0634\u0631 \u0645\u0628\u0643\u0631\u064b\u0627", narration="\u0646\u0635 \u062b\u0627\u0646", style=1)])
    render._init_worker(asdict(proj), 30, 20.0)
    g = render._G; H = g["r"].H

    def frame_at(i, ts):
        fi = int((g["starts"][i] + ts) * g["fps"])
        return np.asarray(Image.frombytes("RGB", (g["r"].W, H), render._frame_bytes(fi))).astype(float)

    def band(img):
        return img[int(H * 0.08):int(H * 0.30)].min(axis=2)

    bp0, bn0 = band(frame_at(0, g["durs"][0] - 0.01)), band(frame_at(1, 1.2))
    mp, mn = bp0 > 190, bn0 > 190
    only_p, only_n = mp & ~mn, mn & ~mp
    bgm = ~(mp | mn)
    base_p = bp0[only_p].mean() - bp0[bgm].mean()
    base_n = bn0[only_n].mean() - bn0[bgm].mean()
    assert only_p.sum() > 500 and only_n.sum() > 500, "the two titles do not differ enough to tell apart"
    assert base_p > 40 and base_n > 40, f"the titles are too dim to measure (prev {base_p:.0f}, next {base_n:.0f})"
    # each scene's own background sits at a different level under the other scene's ink, so the zero point
    # for a region is that region measured on the settled frame of the scene that does not own it
    floor_p = (bn0[only_p].mean() - bn0[bgm].mean()) / base_p
    floor_n = (bp0[only_n].mean() - bp0[bgm].mean()) / base_n
    for p in (0.2, 0.35, 0.5, 0.65, 0.8):
        b = band(frame_at(1, p * render.TRANS))
        bg = b[bgm].mean()
        out = (b[only_p].mean() - bg) / base_p - floor_p
        inn = (b[only_n].mean() - bg) / base_n - floor_n
        assert min(out, inn) < 0.15, f"at p={p:.2f} both scenes' words are on screen (prev {out:.2f}, next {inn:.2f})"
    for p in (0.25, 0.35):
        b = band(frame_at(1, p * render.TRANS)); bg = b[bgm].mean()
        inn = (b[only_n].mean() - bg) / base_n - floor_n
        assert inn < 0.15, f"at p={p:.2f} the incoming words are already drawn at {inn:.2f}: the cut is not at the midpoint"
    for p in (0.65, 0.7, 0.85):
        b = band(frame_at(1, p * render.TRANS)); bg = b[bgm].mean()
        out = (b[only_p].mean() - bg) / base_p - floor_p
        assert out < 0.15, f"at p={p:.2f} the outgoing words are still drawn at {out:.2f}: the cut is not at the midpoint"
    b = band(frame_at(1, 0.55 * render.TRANS)); bg = b[bgm].mean()
    assert (b[only_n].mean() - bg) / base_n - floor_n > 0.3, "the incoming words are not on screen after the cut"
