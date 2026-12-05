"""The backing track, judged by measurement (levels, ducking, spectrum), not by ear.

The first measurement of the original bed found it 24 dB under the voice (about -36 dBFS under narration),
so quiet that the ducking was pointless. Voice-to-music in a normal mix is about 12-18 dB."""
import os
import wave
import numpy as np
import pytest

from gexocreator.core.project import Project, Scene
from gexocreator.video import render, sfx
from tests.test_frame_geometry import _speech_like

SECONDS = 4.0
DURS = [SECONDS + render.LEAD + render.TAIL] * 2


def _wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sfx.SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def _db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.asarray(x, dtype=float) ** 2)) + 1e-12)


@pytest.fixture
def voice(tmp_path):
    sp = _speech_like(SECONDS)
    p = str(tmp_path / "v.wav")
    _wav(p, sp)
    return p, sp


def _mix(tmp_path, voice_path, **kw):
    sc = [Scene(narration="a b", audio_path=voice_path, duration=SECONDS) for _ in range(2)]
    proj = Project(scenes=sc, **kw)
    out = str(tmp_path / f"mix_{len(os.listdir(tmp_path))}.wav")
    render.build_audio(proj, DURS, out)
    return render.read_wav(out)


@pytest.mark.parametrize("mood", sfx.MOODS)
def test_bed_sits_12_to_18_db_under_the_voice_and_is_loud_enough_in_the_gaps(tmp_path, voice, mood):
    vp, sp = voice
    with_m = _mix(tmp_path, vp, music=mood)
    without = _mix(tmp_path, vp, music="off")
    n = min(len(with_m), len(without))
    bed = with_m[:n] - without[:n]                          # the mix is a sum, so the difference is the bed
    a = int(render.LEAD * sfx.SR)
    under = bed[a:a + int(SECONDS * sfx.SR)]
    gap = bed[int((sum(DURS) + 0.1) * sfx.SR):]             # after the last scene: no narration, no duck
    ratio = _db(sp) - _db(under)
    assert 12 <= ratio <= 18, f"{mood}: voice is {ratio:.1f} dB above the bed under narration (want 12 to 18)"
    assert _db(gap) > -34, f"{mood}: bed in the gap is {_db(gap):.1f} dBFS, too quiet to hear"


def test_the_bed_ducks_about_6_db_under_narration_and_comes_back_after(tmp_path, voice):
    vp, _ = voice
    with_m = _mix(tmp_path, vp, music="calm")
    without = _mix(tmp_path, vp, music="off")
    n = min(len(with_m), len(without))
    bed = with_m[:n] - without[:n]
    raw = sfx.music_bed(sum(DURS) + 1.0, "calm")
    n = min(n, len(raw)); bed, raw = bed[:n], raw[:n]
    a = int((render.LEAD + 0.5) * sfx.SR); b = int((render.LEAD + SECONDS - 0.5) * sfx.SR)
    g_under = float(np.dot(bed[a:b], raw[a:b]) / np.dot(raw[a:b], raw[a:b]))
    c = int((sum(DURS) + 0.2) * sfx.SR)
    g_after = float(np.dot(bed[c:n], raw[c:n]) / np.dot(raw[c:n], raw[c:n]))
    assert abs(g_under - render.DUCK) < 0.06, f"gain under narration is {g_under:.2f}, expected {render.DUCK}"
    assert abs(g_after - 1.0) < 0.06, f"gain after the narration is {g_after:.2f}, expected 1.0"


def test_volume_setting_scales_the_bed_and_the_loudest_setting_does_not_clip(tmp_path, voice):
    vp, sp = voice
    off = _mix(tmp_path, vp, music="off")
    levels = {}
    for vol in (0.6, 1.0, 1.6):
        m = _mix(tmp_path, vp, music="upbeat", music_volume=vol)
        n = min(len(m), len(off))
        levels[vol] = _db((m[:n] - off[:n])[int(0.4 * sfx.SR):int(4 * sfx.SR)])
        assert np.abs(m).max() <= 0.98, f"volume {vol}: peak {np.abs(m).max():.3f} clips"
    assert abs((levels[1.0] - levels[0.6]) - 20 * np.log10(1 / 0.6)) < 0.5, f"low setting is {levels[1.0] - levels[0.6]:.1f} dB under normal"
    assert abs((levels[1.6] - levels[1.0]) - 20 * np.log10(1.6)) < 0.5, f"loud setting is {levels[1.6] - levels[1.0]:.1f} dB over normal"


def test_off_leaves_no_music_and_an_unknown_mood_is_silent(tmp_path, voice):
    vp, _ = voice
    off = _mix(tmp_path, vp, music="off")
    calm = _mix(tmp_path, vp, music="calm")
    odd = _mix(tmp_path, vp, music="nonsense")
    assert not np.array_equal(off, calm), "calm and off produced the same mix"
    assert np.array_equal(odd, off), "an unknown mood must be treated as off, never as a surprise track"


def _env_spectrum(x):
    e = np.abs(x)
    k = int(0.02 * sfx.SR)
    e = np.convolve(e, np.ones(k) / k, mode="same")[::k]          # 50 Hz envelope
    e = e - e.mean()
    f = np.fft.rfftfreq(len(e), 0.02)
    return f, np.abs(np.fft.rfft(e))


def test_the_moods_differ_in_the_spectrum_not_only_in_name():
    calm, up = sfx.music_bed(24, "calm"), sfx.music_bed(24, "upbeat")
    f, sc = _env_spectrum(calm[:24 * sfx.SR]); _, su = _env_spectrum(up[:24 * sfx.SR])
    band = (f > 3.3) & (f < 4.2)                                   # eighth notes at 112 bpm = 3.73 Hz
    assert su[band].max() > 2.5 * sc[band].max(), (f"upbeat has {su[band].max():.1f} at the pulse rate against "
                                                 f"{sc[band].max():.1f} for calm: no audible pulse")
    spec = np.abs(np.fft.rfft(calm[:4 * sfx.SR]))
    fr = np.fft.rfftfreq(4 * sfx.SR, 1 / sfx.SR)
    top = fr[np.argsort(spec)[-3:]]
    assert all(200 < x < 360 for x in top), f"the calm pad's strongest tones are {sorted(top.round())} Hz, not the Am chord (220-330)"
    for name, b in (("calm", calm), ("upbeat", up)):
        s = np.abs(np.fft.rfft(b[:8 * sfx.SR])) ** 2
        fr = np.fft.rfftfreq(8 * sfx.SR, 1 / sfx.SR)
        hi = s[fr > 6000].sum() / s.sum()
        assert hi < 0.01, f"{name}: {hi:.1%} of the energy is above 6 kHz (hiss, not a pad)"


def test_old_project_files_load_with_the_music_defaults(tmp_path):
    import json
    p = Project(title="x")
    path = str(tmp_path / "p.json")
    p.save(path)
    d = json.load(open(path)); d.pop("music"); d.pop("music_volume")
    json.dump(d, open(path, "w"))
    q = Project.load(path)
    assert (q.music, q.music_volume) == ("calm", 1.0)


@pytest.mark.parametrize("mood", sfx.MOODS)
def test_the_bed_never_swells_down_to_silence(mood):
    """The first spectrogram showed the bed fading to nothing every 8 seconds (the swell went to zero)."""
    b = sfx.music_bed(40, mood)
    w = sfx.SR // 2
    levels = np.array([_db(b[i:i + w]) for i in range(0, len(b) - w, w)])
    assert levels.max() - levels.min() < 6, f"{mood}: the bed varies by {levels.max() - levels.min():.1f} dB between half-second windows (quietest {levels.min():.1f} dBFS)"


def test_the_music_setting_reaches_the_audio_inside_the_finished_mp4(tmp_path, monkeypatch):
    """Not build_audio on its own: render a real video, decode its audio track with ffmpeg and measure."""
    import subprocess
    from gexocreator.core import pipeline
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    rms = {}
    for mood in ("off", "calm", "upbeat"):
        p = Project(idea="habits", lang="en", aspect="9:16", music=mood)
        p = pipeline.run_all(p, str(tmp_path / mood), demo=True, n_scenes=2)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p.video_path, "-f", "s16le", "-ac", "1", "-ar", "24000", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        rms[mood] = (_db(x), len(x) / sfx.SR)
    for mood in ("calm", "upbeat"):
        assert rms[mood][0] > rms["off"][0] + 0.3, f"{mood} did not raise the mp4's level over no music: {rms}"
    assert rms["off"][1] > 3, f"decoded audio is {rms['off'][1]:.1f}s long"
