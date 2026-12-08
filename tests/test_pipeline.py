import os, subprocess, json
import pytest
from gexocreator.core.project import Project, Scene
from gexocreator.core.pipeline import stage_script, stage_voice, stage_video
from gexocreator.core.gemini import MockBackend
from gexocreator.core.i18n import t, is_rtl
from gexocreator.video.render import word_timing, blend, ASPECTS
from gexocreator.video.text import shape
from PIL import Image




import pytest as _pytest_mod


@_pytest_mod.fixture(autouse=True)
def _no_real_pauses(monkeypatch):
    """The voice stage waits out a per-minute refusal with the number the API gave, which is right
    in the app and wrong in a test: a scripted 429 would sleep half a minute a line."""
    import time as _t
    from gexocreator.core import pipeline as _pl
    monkeypatch.setattr(_t, "sleep", lambda s: None)
    monkeypatch.setattr(_pl.time, "sleep", lambda s: None)

def test_i18n():
    assert t("ar", "generate") != t("en", "generate") and is_rtl("ar") and t("en", "zzz") == "zzz"


def test_word_timing_covers_span():
    w = word_timing("a bb ccc", 1.0, 4.0)
    assert abs(w[0][1] - 1.0) < 1e-6 and abs(w[-1][2] - 4.0) < 1e-6


def test_shape_arabic_changes_text():
    assert shape("مرحبا") != "مرحبا" and shape("abc") == "abc"


def test_blend_kinds():
    a, b = Image.new("RGB", (64, 36), "red"), Image.new("RGB", (64, 36), "blue")
    for k in ("fade", "slide", "zoom", "wipe"):
        assert blend(a, b, 0.5, k).size == (64, 36)


def test_project_roundtrip(tmp_path):
    p = stage_script(Project(idea="x"), MockBackend(), 3)
    f = str(tmp_path / "p.json"); p.save(f)
    assert len(Project.load(f).scenes) == 3


def test_end_to_end_ar_vertical(tmp_path):
    p = Project(idea="اختبار", lang="ar", aspect="9:16")
    b = MockBackend()
    stage_script(p, b, 2); stage_voice(p, b, str(tmp_path)); stage_video(p, str(tmp_path))
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "json", p.video_path])
    s = json.loads(out)["streams"][0]
    assert (s["width"], s["height"]) == ASPECTS["9:16"] and p.stage == "video"


def test_music_bed_ducks_under_voice(tmp_path):
    import numpy as np, wave
    from gexocreator.video.render import build_audio, LEAD
    from gexocreator.video import sfx
    p = Project(idea="x"); stage_script(p, MockBackend(), 2); stage_voice(p, MockBackend(), str(tmp_path))
    durs = [s.duration + 0.85 for s in p.scenes]
    build_audio(p, durs, str(tmp_path / "a.wav"), music=True)
    build_audio(p, durs, str(tmp_path / "b.wav"), music=False)
    rd = lambda f: np.frombuffer(wave.open(str(tmp_path / f)).readframes(10**9), dtype=np.int16).astype(float)
    a, b = rd("a.wav"), rd("b.wav")
    assert len(a) == len(b) and np.abs(a - b).max() > 0 and np.abs(a).max() <= 32767


def test_spectrum_bars_range():
    import numpy as np
    from gexocreator.video.render import spectrum_bars
    from gexocreator.video import sfx
    tone = np.sin(2 * np.pi * 440 * np.arange(sfx.SR) / sfx.SR).astype(np.float32) * 0.5
    b = spectrum_bars(tone, 0.5)
    assert len(b) == 28 and 0 <= b.min() and b.max() <= 1 and b.max() > 0.2
    assert spectrum_bars(tone, -1).sum() == 0 and spectrum_bars(None, 1).sum() == 0


def test_model_fallback_and_retry():
    from gexocreator.core.gemini import _first_ok, GeminiError
    seen = []
    def call(m):
        seen.append(m)
        if m in ("a", "b"):
            raise GeminiError("HTTP 503: busy" if m == "a" else "HTTP 404: gone")
        return "ok"
    assert _first_ok(["a", "b", "c"], call, sleep=lambda s: None) == "ok" and seen == ["a", "b", "c"]
    def bad(m): raise GeminiError("HTTP 401: key")
    import pytest
    with pytest.raises(GeminiError): _first_ok(["a"], bad, sleep=lambda s: None)


def test_trim_silence(tmp_path):
    import struct
    from gexocreator.core.gemini import write_wav, trim_silence, SAMPLE_RATE
    sil = b"\x00\x00" * SAMPLE_RATE
    tone = b"".join(struct.pack("<h", 8000 if i % 40 < 20 else -8000) for i in range(SAMPLE_RATE // 2))
    f = str(tmp_path / "a.wav"); write_wav(f, sil + tone + sil)
    d = trim_silence(f)
    assert 0.6 < d < 0.75


def test_parallel_render_matches_serial(tmp_path):
    import subprocess
    from gexocreator.video.render import render_video
    p = Project(idea="x", aspect="1:1"); b = MockBackend()
    stage_script(p, b, 2); stage_voice(p, b, str(tmp_path))
    for sc in p.scenes: sc.duration = 1.6
    a = render_video(p, str(tmp_path / "s.mp4"), workers=1)
    c = render_video(p, str(tmp_path / "p.mp4"), workers=2)
    def md5(f):
        return subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", f, "-map", "0:v", "-f", "md5", "-"]).decode()
    assert md5(a) == md5(c)


def test_portrait_layout_no_overlap():
    from gexocreator.video.render import SceneRenderer
    from gexocreator.core.project import Scene
    r = SceneRenderer(720, 1280, "en")
    sc = Scene(title="A very long title that needs two lines to fit", bullets=["x " * 20, "short", "another quite long bullet point here for wrapping"])
    L = r.layout(sc)
    last = L["bullets"][-1]
    bullets_end = last[3] + len(last[1]) * last[0].size * 1.3
    base, mh = L["bars"]
    assert bullets_end <= base - mh * 0.9 + 1 and len(L["title"]) <= 2
    assert all(w <= 720 for _, ln, w, _, _ in L["bullets"])


def test_bars_never_land_on_the_bullets_in_any_aspect():
    """A square frame has less height than a portrait one, and the bars used to be drawn on top of the last bullet."""
    from gexocreator.video.render import SceneRenderer, ASPECTS
    from gexocreator.core.project import Scene
    for aspect, (W, H) in ASPECTS.items():
        for lang in ("en", "ar"):
            sc = Scene(title="تحديد الأولويات في بداية اليوم" if lang == "ar" else "Start Ridiculously Small",
                       bullets=["حدد 3 مهام رئيسية" if lang == "ar" else "Pick ONE simple habit",
                                "ابدأ بالمهام الصعبة أولا" if lang == "ar" else "Keep it under 2 minutes",
                                "تجنب تشتت الذهن" if lang == "ar" else "Avoid habit burnout"])
            L = SceneRenderer(W, H, lang).layout(sc)
            last = L["bullets"][-1]
            bullets_end = last[3] + len(last[1]) * last[0].size * 1.3
            base, mh = L["bars"]
            assert bullets_end <= base - mh + 1, f"{aspect}/{lang}: bars overlap the last bullet"


def test_all_motifs_render():
    from gexocreator.video.render import SceneRenderer
    from gexocreator.core.project import Scene
    r = SceneRenderer(640, 360, "en")
    for st in range(5):
        im = r.frame(Scene(title="T", bullets=["a"], narration="x", style=st), 2.0, 5, 0)
        assert im.size == (640, 360)


def test_word_timing_follows_pause():
    import numpy as np
    from gexocreator.video.render import word_timing_audio, word_timing
    from gexocreator.video import sfx
    sr = sfx.SR
    tone = lambda d: (np.sin(2 * np.pi * 200 * np.arange(int(d * sr)) / sr) * 0.3).astype(np.float32)
    sig = np.concatenate([tone(1.0), np.zeros(int(1.0 * sr), np.float32), tone(1.0)])   # pause in the middle
    w = word_timing_audio("aa bb cc dd", 0.0, sig)
    assert len(w) == 4
    flat = word_timing("aa bb cc dd", 0.0, 3.0)
    # 2nd word must end by ~1.0 s (before the pause) in audio timing, but the flat timing puts it at 1.5 s
    assert w[1][1] < 1.0 and w[2][1] >= 1.9
    assert w[2][1] > flat[2][1]
    assert word_timing_audio("x y", 0.0, np.zeros(10, np.float32))[0][0] == "x"


def test_picture_and_logo(tmp_path):
    from PIL import Image
    from gexocreator.video.render import SceneRenderer
    from gexocreator.core.project import Scene
    pic = tmp_path / "p.png"; Image.new("RGB", (400, 300), (250, 20, 20)).save(pic)
    logo = tmp_path / "l.png"; Image.new("RGBA", (100, 40), (0, 255, 0, 255)).save(logo)
    r = SceneRenderer(640, 360, "en"); r.logo_path = str(logo)
    im = r.frame(Scene(title="T", narration="x", image_path=str(pic)), 1.0, 5, 0)
    px = im.getpixel((20, 340))
    assert px[0] > px[1] + 40                       # red picture, darkened but present
    assert im.getpixel((640 - 30, 20))[1] > 150     # green logo top-right
    bad = r.frame(Scene(title="T", narration="x", image_path="/nope.png"), 1.0, 5, 0)
    assert bad.size == (640, 360)                   # falls back to gradient


def test_bullets_share_one_column_in_both_languages():
    """Short and long bullets must start on the same edge; centring each row staggered them."""
    import numpy as np
    from gexocreator.video.render import SceneRenderer, PALETTES
    from gexocreator.core.project import Scene
    sc = Scene(title="Habits", style=0,
               bullets=["Short one", "A much longer bullet that wraps over two lines for sure", "Mid length here"])
    for lang, side in (("en", "left"), ("ar", "right")):
        r = SceneRenderer(720, 1280, lang)
        L = r.layout(sc)
        img = np.array(r.frame(sc, 3.0, 5, 0).convert("RGB")).astype(int)
        accent = np.array(PALETTES[0][2])
        xs = []
        for bf, lines, bw, yy, dot in L["bullets"]:
            band = img[int(yy):int(yy) + int(bf.size * 1.3), :, :]
            cols = np.where((np.abs(band - accent).sum(axis=2) < 30).any(axis=0))[0]
            assert cols.size, f"no bullet dot drawn in the {lang} frame"
            xs.append(int(cols.min()) if side == "left" else int(cols.max()))
        assert max(xs) - min(xs) <= 1, f"{lang} bullets drifted across columns: {xs}"


def test_no_bullet_scene_is_one_centred_block():
    """Hook/outro scenes have no bullets, so the title, rule and bars must read as one block
    instead of the title hugging the top with the bars sunk to the caption and a dead band between."""
    from gexocreator.video.render import SceneRenderer
    from gexocreator.core.project import Scene
    for aspect, (W, H) in ASPECTS.items():
        for lang in ("en", "ar"):
            r = SceneRenderer(W, H, lang)
            sc = Scene(title="Keep a consistent sleep schedule" if lang == "en" else "تحديد جدول نوم منتظم",
                       narration="x y z", bullets=[])
            L = r.layout(sc)
            rule_bottom = L["ty"] + L["title_h"] + L["tf"].size * 0.18 + 6
            bars_top = L["bars"][0] - 6 - L["bars"][1]
            gap = bars_top - rule_bottom
            assert 0 <= gap <= H * 0.12, (aspect, lang, gap)
            # the block is centred, not glued to the top anchor
            assert L["ty"] >= int(H * 0.10) - 1, (aspect, lang, L["ty"])


def test_captions_break_on_punctuation():
    """A caption that opens mid-phrase looks broken to a viewer even when the audio is fine, so
    chunks break after sentence and clause punctuation and fall back to the word count only when a
    single clause runs long."""
    from gexocreator.video.render import SceneRenderer, word_timing
    for lang, text in (("en", "Small steps win. Start with one thing, then add the next. Keep going."),
                       ("ar", "الخطوات الصغيرة تفوز. ابدأ بشيء واحد، ثم أضف التالي. استمر.")):
        for aspect, (W, H) in ASPECTS.items():
            r = SceneRenderer(W, H, lang)
            max_words = 5 if H > W else 7
            tim = word_timing(text, 0.35, 6.0)
            words = [w for w, _, _ in tim]
            chunks = r._caption_chunks(tim, max_words)
            assert [i for c in chunks for i in c] == list(range(len(words)))  # every word once, in order
            assert all(len(c) <= max_words for c in chunks)
            assert all(len(c) > 1 for c in chunks), chunks
            for k, c in enumerate(chunks[1:], 1):
                prev = words[c[0] - 1]
                assert prev[-1] in ".،,؟!?;:۔" or len(chunks[k - 1]) == max_words, (lang, aspect, chunks)


def test_captions_never_end_on_a_function_word():
    """A word-count cut must not strand a function word at the end of a caption: "transformed my"
    reads as broken, so the article, preposition, possessive or conjunction moves to the next chunk."""
    from gexocreator.video.render import SceneRenderer, word_timing, FUNCTION_WORDS
    for lang, text in (("en", "Going to bed and waking up at the exact same time every day transformed my circadian rhythm."),
                       ("ar", "الذهاب إلى النوم والاستيقاظ في نفس الوقت كل يوم غيّر إيقاعي اليومي."),
                       # two function words in a row at a word-count cut: "…my sleep in a" leaves "in"
                       # stranded when only the last one moves, and that is the caption a viewer reads
                       ("en", "This scene explains one part of three habits that improved my sleep in a simple, clear way."),
                       ("ar", "ثلاث عادات حسّنت نومي في أسلوب بسيط وواضح.")):
        for aspect, (W, H) in ASPECTS.items():
            r = SceneRenderer(W, H, lang)
            tim = word_timing(text, 0.35, 6.0)
            for c in r._caption_chunks(tim, 5 if H > W else 7):
                last = tim[c[-1]][0]
                if last[-1] in ".،,؟!?:;۔" or len(c) < 3:
                    continue
                assert last.strip('"\'»)”,،.؟!?:;').lower() not in FUNCTION_WORDS[lang], (lang, aspect, c)


def test_voice_cache_revoices_only_changed_scenes(tmp_path):
    """A re-render must re-voice the scenes whose text changed and reuse the rest, so new words never
    play over an old recording."""
    from gexocreator.core.pipeline import stage_voice
    from gexocreator.core.gemini import MockBackend
    from gexocreator.core.project import Scene
    b = MockBackend()
    calls = []
    orig = b.tts
    b.tts = lambda text, voice, out: (calls.append(text), orig(text, voice, out))[1]
    cache = str(tmp_path / "cache")
    p1 = Project(id="p1", voice="Kore", scenes=[Scene(narration="one two"), Scene(narration="three four")])
    stage_voice(p1, b, str(tmp_path / "w1"), cache_dir=cache)
    assert len(calls) == 2
    p2 = Project(id="p2", voice="Kore", scenes=[Scene(narration="one two"), Scene(narration="three four changed")])
    stage_voice(p2, b, str(tmp_path / "w2"), cache_dir=cache)
    assert len(calls) == 3                      # only the edited scene was voiced again
    assert p2.scenes[0].duration > 0 and p2.scenes[1].duration > 0


def test_render_variant_writes_its_own_file_and_leaves_the_project_alone(tmp_path, monkeypatch):
    from gexocreator.core import pipeline
    p = Project(id="abc", title="abc", aspect="16:9", scenes=[Scene(narration="x", duration=1.0)])
    seen = {}
    def fake_render(proj, out, progress=None):
        seen["aspect"] = proj.aspect
        open(out, "wb").write(b"v")
        return out
    monkeypatch.setattr("gexocreator.video.render.render_video", fake_render)
    out = pipeline.render_variant(p, "9:16", str(tmp_path))
    assert out.endswith("abc.9x16.mp4") and os.path.exists(out)
    assert seen["aspect"] == "9:16"
    assert p.aspect == "16:9" and p.variants == {}, "the project itself is untouched"
    with pytest.raises(ValueError):
        pipeline.render_variant(p, "16:9", str(tmp_path))


# ---------- one layout rule for every bullet count
def _scene(n_bullets, title="Start Ridiculously Small"):
    bullets = ["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"][:n_bullets]
    return Scene(title=title, bullets=bullets)


def _bars_top(L):
    return L["bars"][0] - L["bar_h"]


def _bullets_ink_end(L):
    """Bottom of the last bullet's ink: its own trailing line spacing is not a visual gap."""
    bf, lines, _, y, _ = L["bullets"][-1]
    return y + (len(lines) - 1) * bf.size * 1.3 + bf.size


def _bars_bottom(L):
    return L["bars"][0] + 0.35 * L["bar_h"]


def test_bars_hang_a_fixed_gap_under_the_last_bullet_in_every_aspect():
    """Two bullets used to leave a hole: the bars stayed anchored near the caption while the text
    ended far above them. The gap is now the same whether the scene has two bullets or three."""
    from gexocreator.video.render import SceneRenderer
    for aspect, (W, H) in ASPECTS.items():
        for n in (2, 3):
            L = SceneRenderer(W, H, "en").layout(_scene(n))
            gap = _bars_top(L) - _bullets_ink_end(L)
            assert abs(gap - H * 0.05) <= 2, (aspect, n, gap)


def test_the_scene_block_is_centred_in_the_band_above_the_caption():
    from gexocreator.video.render import SceneRenderer
    for aspect, (W, H) in ASPECTS.items():
        for n in (2, 3):
            for lang in ("en", "ar"):
                title = "تحديد الأولويات في بداية اليوم" if lang == "ar" else "Start Ridiculously Small"
                L = SceneRenderer(W, H, lang).layout(_scene(n, title))
                top, bot = L["band"]
                assert L["ty"] >= top - 1 and _bars_bottom(L) <= bot + 1, (aspect, n, lang)
                above, below = L["ty"] + L["title_off"] - top, bot - _bars_bottom(L)
                assert abs(above - below) <= 3, (aspect, n, lang, above, below)


def test_a_two_line_title_keeps_the_block_inside_the_band():
    from gexocreator.video.render import SceneRenderer
    long_title = "A very long title that needs two lines to fit"
    for aspect, (W, H) in ASPECTS.items():
        for n in (2, 3):
            L = SceneRenderer(W, H, "en").layout(_scene(n, long_title))
            top, bot = L["band"]
            assert len(L["title"]) <= 2, (aspect, n)
            assert L["ty"] >= top - 1 and _bars_bottom(L) <= bot + 1, (aspect, n)
            assert abs((L["ty"] + L["title_off"] - top) - (bot - _bars_bottom(L))) <= 3, (aspect, n)


def test_a_two_bullet_scene_has_no_hole_in_the_middle():
    """The measured defect: 30% of a 9:16 frame was dead space between the last bullet and the bars."""
    from gexocreator.video.render import SceneRenderer
    for aspect, (W, H) in ASPECTS.items():
        L = SceneRenderer(W, H, "en").layout(_scene(2))
        assert (_bars_top(L) - _bullets_ink_end(L)) < H * 0.08, aspect


def test_the_bar_box_shrinks_to_the_narration_it_carries(tmp_path):
    """A quiet line must not reserve the full bar box: the air above short bars reads as a hole."""
    import wave
    import numpy as np
    from gexocreator.video.render import SceneRenderer, sfx
    sr = sfx.SR
    t = np.linspace(0, 1.0, sr, endpoint=False)
    sig = (0.06 * np.sin(2 * np.pi * 300 * t) * 32767).astype("int16")
    path = tmp_path / "quiet.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(sig.tobytes())
    base = dict(title="Start Ridiculously Small", bullets=["Pick ONE simple habit", "Keep it under 2 minutes"])
    loud = Scene(**base)
    quiet = Scene(**base, audio_path=str(path), duration=1.0)
    Ll = SceneRenderer(720, 1280, "en").layout(loud)
    Lq = SceneRenderer(720, 1280, "en").layout(quiet)
    assert Lq["bar_h"] < Ll["bar_h"], "a quiet narration gets a shorter bar box"
    gap = _bars_top(Lq) - _bullets_ink_end(Lq)
    assert abs(gap - 1280 * 0.05) <= 2, gap


# ---------- failure modes
def test_a_missing_key_is_an_error_not_a_silent_mock(monkeypatch):
    from gexocreator.core import pipeline, config
    monkeypatch.setattr(config, "get_secret", lambda k: "")
    with pytest.raises(pipeline.MissingKey):
        pipeline.get_backend(demo=False)
    assert isinstance(pipeline.get_backend(demo=True), MockBackend)


def test_a_voice_run_that_dies_keeps_the_scenes_it_already_voiced(tmp_path, monkeypatch):
    from gexocreator.core import pipeline

    class Flaky(MockBackend):
        """Same backend on both runs - the voice cache is keyed by the backend, so a different one
        would legitimately miss. It dies on the third scene and works when retried."""
        def __init__(self):
            self.voiced = []
            self.fail_at = 2

        def tts(self, text, voice, out):
            if len(self.voiced) == self.fail_at:
                raise RuntimeError("network: connection reset by peer")
            self.voiced.append(text)
            return MockBackend.tts(self, text, voice, out)

    monkeypatch.setattr(pipeline, "stage_video", lambda p, workdir, progress=None: setattr(p, "stage", "video"))
    p = Project(idea="x")
    pipeline.stage_script(p, MockBackend(), 3)
    dying = Flaky()
    monkeypatch.setattr(pipeline, "get_backend", lambda demo=False, on_fallback=None, text_model="": dying)
    with pytest.raises(RuntimeError):
        pipeline.run_all(p, str(tmp_path), demo=False)

    from gexocreator.core import naming
    saved = Project.load(naming.project_file(p, str(tmp_path)))
    assert saved.stage == "script", "the run stopped in the voice stage and says so"
    assert saved.scenes[0].duration > 0 and saved.scenes[1].duration > 0
    assert not saved.scenes[2].duration, "the scene it never reached stays empty"
    cache = tmp_path / pipeline.CACHE
    assert len(list(cache.glob("*.wav"))) == 2, "the two voiced scenes are on disk, not lost"

    dying.fail_at = 99          # the network is back
    dying.voiced.clear()
    resumed = Project.load(naming.project_file(p, str(tmp_path)))
    pipeline.run_all(resumed, str(tmp_path), demo=False)
    assert len(dying.voiced) == 1, "the retry voices only the scene that is missing, not the two it already has"
    assert resumed.stage == "video"


def test_the_project_records_which_backend_made_it(tmp_path, monkeypatch):
    from gexocreator.core import pipeline
    monkeypatch.setattr(pipeline, "stage_video", lambda p, workdir, progress=None: setattr(p, "stage", "video"))
    mock = Project(idea="x")
    pipeline.run_all(mock, str(tmp_path), demo=True)
    assert mock.backend == "stand-in", "a demo run must never look like real Gemini output"

    class Realish:                       # same surface, not the mock class
        def script(self, *a, **k): return MockBackend().script(*a, **k)
        def tts(self, *a, **k): return MockBackend().tts(*a, **k)

    monkeypatch.setattr(pipeline, "get_backend", lambda demo=False, on_fallback=None, text_model="": Realish())
    real = Project(idea="y")
    pipeline.run_all(real, str(tmp_path), demo=False)
    assert real.backend == "gemini"


def test_a_project_that_switched_writer_passes_that_writer_to_the_backend(tmp_path, monkeypatch):
    """التحويل إلى موديل نص آخر يُحفظ على المشروع، والتشغيل يمرّره إلى الخلفية بدل إعدادات التطبيق:
    وإلا صار التحويل زينة في الواجهة بلا أثر على من يكتب النص."""
    from gexocreator.core import pipeline
    from gexocreator.core.project import Project

    seen = {}

    def fake(demo=False, on_fallback=None, text_model=""):
        seen["text_model"] = text_model
        raise RuntimeError("stop here: the wiring is what is under test")

    monkeypatch.setattr(pipeline, "get_backend", fake)
    p = Project(idea="a topic", text_model="gemini-3.6-flash")
    with pytest.raises(RuntimeError):
        pipeline.run_all(p, str(tmp_path))
    assert seen["text_model"] == "gemini-3.6-flash", seen


def test_a_per_minute_voice_limit_is_waited_out_instead_of_ending_the_run(tmp_path, monkeypatch):
    """قياس على تشغيل حقيقي: خمسة مشاهد = خمسة نداءات صوت متتالية، والحد المجاني للصوت الخفيف ثلاثة في
    الدقيقة، فأنهى السطر الرابع التشغيل كله ببطاقة "أعد المحاولة بعد 27 ثانية". لا شيء كان معطوباً في
    المشروع؛ التطبيق سأل أسرع مما يسمح المفتاح. الانتظار هو ما يفعله إنسان، والرقم من الرفض نفسه."""
    import time as _time
    import wave as _wave

    from gexocreator.core import pipeline
    from gexocreator.core.gemini import QuotaError
    from gexocreator.core.project import Project, Scene

    waits = []
    monkeypatch.setattr(_time, "sleep", lambda s: waits.append(s))

    class B:
        last_usage = {}

        def __init__(self):
            self.calls = 0

        def tts(self, text, voice, out):
            self.calls += 1
            if self.calls == 4:
                raise QuotaError("HTTP 429: limit: 3, model: gemini-3.8-flash-lite-tts", 27.6,
                                 limit=3, model="gemini-3.8-flash-lite-tts", per_day=False)
            with _wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(b"\x00\x00" * 2400)
            return 0.1

    p = Project(title="pause", idea="x", lang="ar")
    p.scenes = [Scene(narration=f"سطر رقم {i}") for i in range(5)]
    b = B()
    pipeline.stage_voice(p, b, str(tmp_path))
    assert p.stage == "voice", p.stage
    assert b.calls == 6, b.calls          # the refused line was asked twice, not dropped
    assert waits and 27 <= waits[0] <= 29, waits
    assert all(sc.duration > 0 for sc in p.scenes), [sc.duration for sc in p.scenes]


def test_a_spent_daily_voice_is_not_waited_out(tmp_path, monkeypatch):
    """الحصة اليومية تعود بعد ساعات: الانتظار هنا تعليق للتطبيق، والبطاقة تعرض التحويل بدلاً منه."""
    import time as _time

    import pytest as _pytest

    from gexocreator.core import pipeline
    from gexocreator.core.gemini import QuotaError
    from gexocreator.core.project import Project, Scene

    waits = []
    monkeypatch.setattr(_time, "sleep", lambda s: waits.append(s))

    class B:
        last_usage = {}

        def tts(self, text, voice, out):
            raise QuotaError("HTTP 429: limit: 10", 58000.0, limit=10, model="m", per_day=True)

    p = Project(title="spent", idea="x", lang="ar")
    p.scenes = [Scene(narration="سطر")]
    with _pytest.raises(QuotaError):
        pipeline.stage_voice(p, B(), str(tmp_path))
    assert waits == [], waits


def test_a_spent_daily_voice_switches_the_project_to_the_next_one_by_itself(tmp_path, monkeypatch):
    """قياس على تشغيل حقيقي: الصوت المثبَّت كان منتهياً قبل السطر الأول، والطريق الوحيد إلى فيديو كان زراً
    يضغطه المستخدم. الآن ينتقل المشروع بنفسه إلى الصوت التالي في سلسلة هذا المفتاح، ويعيد تسجيل كل سطر به -
    فالفيديو يبقى بصوت واحد - والإشعار يقول أي صوت ولماذا."""
    import time as _time
    import wave as _wave

    from gexocreator.core import pipeline
    from gexocreator.core.gemini import QuotaError
    from gexocreator.core.project import Project, Scene

    monkeypatch.setattr(_time, "sleep", lambda s: None)
    said = []

    class B:
        tts_models = ["voice-a", "voice-b"]
        last_usage = {}

        def __init__(self):
            self.pinned = ""
            self.voiced = []

        def pin_voice(self, model):
            self.pinned = model

        @property
        def tts_tag(self):
            return self.pinned or "voice-a"

        def tts(self, text, voice, out):
            if self.pinned == "voice-a":
                raise QuotaError("HTTP 429: limit: 10, model: voice-a", 58000.0,
                                 limit=10, model="voice-a", per_day=True)
            self.voiced.append(self.pinned)
            with _wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(b"\x00\x00" * 2400)
            self.last_usage = {"model": self.pinned}
            return 0.1

    p = Project(title="switch", idea="x", lang="ar")
    p.scenes = [Scene(narration=f"سطر {i}") for i in range(3)]
    b = B()
    pipeline.stage_voice(p, b, str(tmp_path), on_fallback=lambda m, why, nxt: said.append((m, why, nxt)))

    assert p.stage == "voice", p.stage
    assert p.voice_model == "voice-b", p.voice_model
    assert b.pinned == "voice-b", b.pinned
    assert b.voiced == ["voice-b"] * 3, b.voiced        # one narrator for the whole video
    assert said and said[0][0] == "voice-a" and said[0][2] == "voice-b", said
    assert "quota" in said[0][1].lower() or "429" in said[0][1], said


def test_a_spent_voice_with_nothing_live_left_still_stops_and_leaves_the_card(tmp_path, monkeypatch):
    import time as _time

    import pytest as _pytest

    from gexocreator.core import pipeline
    from gexocreator.core.gemini import QuotaError
    from gexocreator.core.project import Project, Scene

    monkeypatch.setattr(_time, "sleep", lambda s: None)

    class B:
        tts_models = ["voice-a"]
        last_usage = {}

        def pin_voice(self, model):
            pass

        def tts(self, text, voice, out):
            raise QuotaError("HTTP 429: limit: 10, model: voice-a", 58000.0,
                             limit=10, model="voice-a", per_day=True)

    p = Project(title="none", idea="x", lang="ar")
    p.scenes = [Scene(narration="سطر")]
    with _pytest.raises(QuotaError):
        pipeline.stage_voice(p, B(), str(tmp_path))


def test_the_proofread_pass_corrects_what_gets_voiced_and_keeps_the_draft(tmp_path):
    """ما يُسجَّل ويُكتب في الكابشن هو النص المصحَّح، لا المسودة، والمسودة تبقى على المشهد ليُرى ما غيّرته
    المراجعة."""
    from gexocreator.core.pipeline import stage_proof
    from gexocreator.core.project import Project, Scene

    class B:
        def proofread(self, script, lang):
            rows = [dict(s) for s in script["scenes"]]
            rows[0]["narration"] = "نص مصحَّح"
            rows[0]["bullets"] = ["نقطة مصحَّحة"]
            return {"scenes": rows}

    p = Project(title="proof", idea="x", lang="ar")
    p.scenes = [Scene(narration="نص بخطأ", bullets=["نقطة"]), Scene(narration="سطر سليم")]
    stage_proof(p, B())
    assert p.proofed is True
    assert p.scenes[0].narration == "نص مصحَّح", p.scenes[0].narration
    assert p.scenes[0].draft_narration == "نص بخطأ", p.scenes[0].draft_narration
    assert p.scenes[0].bullets == ["نقطة مصحَّحة"]
    assert p.scenes[1].narration == "سطر سليم" and p.scenes[1].draft_narration == "سطر سليم"


def test_a_failed_proofread_keeps_the_writers_text_and_says_so(tmp_path):
    """مراجعة تفشل ليست مشروعاً فاشلاً: يبقى نص الكاتب، واللافتة تقول إن المراجعة لم تصل."""
    from gexocreator.core.i18n import t
    from gexocreator.core.pipeline import stage_proof
    from gexocreator.core.project import Project, Scene

    said = []

    class B:
        def proofread(self, script, lang):
            raise RuntimeError("HTTP 503: busy")

    p = Project(title="fail", idea="x", lang="ar")
    p.scenes = [Scene(narration="نص الكاتب")]
    stage_proof(p, B(), on_fallback=lambda m, why, nxt: said.append(why))
    assert p.scenes[0].narration == "نص الكاتب"
    assert p.proofed is False
    assert said == ["proof_failed"], said
    # والجملة التي تظهر في اللافتة موجودة بالعربية والإنجليزية
    assert t("en", "proof_failed") == "The proofread pass did not answer, so the writer's own wording was used."
    assert t("ar", "proof_failed") == "لم تصل مراجعة اللغة، فاستُخدم نص الكاتب كما هو."


def test_a_half_proofread_is_rejected_whole(tmp_path):
    """ردٌّ ناقص الصفوف أو بصف فارغ لا يُطبَّق نصفه: نصف تصحيح أسوأ من لا شيء."""
    from gexocreator.core.pipeline import stage_proof
    from gexocreator.core.project import Project, Scene

    class B:
        def proofread(self, script, lang):
            return {"scenes": [{"narration": "سطر أول مصحَّح"}]}      # صف واحد لثلاثة مشاهد

    p = Project(title="half", idea="x", lang="ar")
    p.scenes = [Scene(narration="أ"), Scene(narration="ب"), Scene(narration="ج")]
    stage_proof(p, B())
    assert [s.narration for s in p.scenes] == ["أ", "ب", "ج"]
    assert p.proofed is False


def test_a_resumed_project_does_not_get_proofread_twice(tmp_path):
    """المراجعة مرة واحدة لكل نص: مشروع أُعيد فتحه بعد التصحيح لا يُراجع من جديد، وإلا غيّر النص بعد أن سُجّل."""
    from gexocreator.core.project import Project, Scene

    p = Project(title="resume", idea="x", lang="ar", stage="script", proofed=True)
    p.scenes = [Scene(narration="نص مصحَّح", draft_narration="نص بخطأ")]
    path = str(tmp_path / "project.json")
    p.save(path)
    back = Project.load(path)
    assert back.proofed is True
    assert back.scenes[0].narration == "نص مصحَّح"
    assert back.scenes[0].draft_narration == "نص بخطأ"


def test_a_proofread_that_changes_a_figure_is_rejected_whole():
    """ردٌّ غيّر رقماً يُرفض كله: لا نصف تصحيح، والنص الذي يُقرأ ويُكتب في الكابشن يبقى نص الكاتب."""
    from gexocreator.core.i18n import t
    from gexocreator.core.pipeline import stage_proof
    from gexocreator.core.project import Project, Scene

    said = []

    class B:
        def proofread(self, script, lang):
            rows = [dict(s) for s in script["scenes"]]
            rows[0]["narration"] = "سبعون بالمئة 60% من الناس لا ينامون"     # الرقم تغيّر من 70 إلى 60
            rows[1]["narration"] = "سطر ثانٍ مصحَّح"
            return {"scenes": rows}

    p = Project(title="figures", idea="x", lang="ar")
    p.scenes = [Scene(narration="سبعون بالمئة 70% من الناس لا ينامون"), Scene(narration="سطر ثانٍ")]
    stage_proof(p, B(), on_fallback=lambda m, why, nxt: said.append(why))
    assert p.proofed is False
    assert [s.narration for s in p.scenes] == ["سبعون بالمئة 70% من الناس لا ينامون", "سطر ثانٍ"]
    assert said == ["proof_numbers"], said
    assert t("en", "proof_numbers") == "The proofread pass changed a number, so the writer's own wording was used."
    assert t("ar", "proof_numbers") == "غيّرت مراجعة اللغة رقماً، فاستُخدم نص الكاتب كما هو."
