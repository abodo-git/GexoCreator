"""The real Gemini client, over HTTP, against a stub on 127.0.0.1 that answers in the same shape.

Nothing leaves the machine: the stub stands in for generativelanguage.googleapis.com. This is the closest
check to a live run that does not need the user's key - the same GeminiBackend code, the same request
bodies, real base64 PCM decoded to a real wav file, real durations, real caption timing. What it cannot
show is how Gemini's own voice sounds or how it words a script; it does show that everything on our side
of the wire works, and that a failure reaches the user as the right sentence."""
import base64
import json
import math
import os
import struct
import subprocess
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest

from gexocreator.core import gemini
from gexocreator.core.errors import classify, friendly
from gexocreator.core.gemini import GeminiBackend
from gexocreator.core.pipeline import stage_script, stage_voice, stage_video

@pytest.fixture(autouse=True)
def _no_real_pauses(monkeypatch):
    """The voice stage now waits out a per-minute refusal using the number the API itself gave, which is
    right in the app and wrong in a test: a scripted 429 would make the suite sleep half a minute a line."""
    from gexocreator.core import pipeline
    monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)

from gexocreator.core.project import Project

RATE = 24000
BURST, GAP, PAD = 0.25, 0.15, 0.08      # three voiced bursts, two gaps, then trim_silence pads both ends


def _pcm(bursts=3, rate=RATE):
    """Voice-shaped audio: three short two-tone bursts, silence between and around them."""
    def tone(dur, f0):
        n = int(dur * rate)
        t = np.arange(n) / rate
        env = np.minimum(1.0, np.minimum(t / 0.02, (dur - t) / 0.04))
        return 0.5 * env * (np.sin(2 * math.pi * f0 * t) + 0.4 * np.sin(2 * math.pi * 2.3 * f0 * t))
    parts = [np.zeros(int(0.5 * rate))]                       # half a second of lead-in silence to trim
    for i in range(bursts):
        parts.append(tone(BURST, 175 + 40 * i))
        if i < bursts - 1:
            parts.append(np.zeros(int(GAP * rate)))
    parts.append(np.zeros(int(0.6 * rate)))                   # trailing silence, also trimmed
    return (np.concatenate(parts) * 32767).astype("<i2").tobytes()


GOOD = {"title": "عنوان", "caption": "تعليق", "hashtags": ["#a"], "hook": "هل تعلم أن هذا أسرع؟",
        "scenes": [{"title": "أسرع", "narration": "هل تعلم أن هذا أسرع؟ ثم يشرح المشهد الفكرة ببساطة.",
                    "bullets": ["نقطة أولى", "نقطة ثانية"]},
                   {"title": "أبسط", "narration": "المشهد الثاني يوضح الجزء التالي بسهولة.", "bullets": []}]}
GREETING = {**GOOD, "hook": "في هذا الفيديو نتحدث عن السرعة",
            "scenes": [{"title": "مقدمة", "narration": "في هذا الفيديو نتحدث عن السرعة. ثم يشرح المشهد الفكرة.",
                        "bullets": []}, GOOD["scenes"][1]]}


class Stub:
    """What the stub server answers, and what it was asked."""

    def __init__(self):
        self.scripts = [GOOD]      # popped in order; a tuple (code, body) is returned as an HTTP error
        self.calls = []
        self.audio = None          # (bytes, mime) for the TTS answer; None means raw 24 kHz PCM
        self.models = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
                       "gemini-3.1-flash-lite", "gemini-flash-latest", "gemini-3.8-flash-tts",
                       "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
        self.list_code = 200
        self.list_calls = 0
        self.fail_text = ""        # a TTS request whose text contains this answers 429 until it is cleared


def _make_server(stub):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):          # listModels, which the backend asks for once
            stub.list_calls += 1
            if stub.list_code != 200:
                return self._send(stub.list_code, {"error": {"code": stub.list_code, "message": "listing refused"}})
            self._send(200, {"models": [{"name": "models/" + n} for n in stub.models]})

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
            stub.calls.append({"path": self.path, "key": self.headers.get("x-goog-api-key"), "body": body})
            gc = body.get("generationConfig") or {}
            if gc.get("responseModalities"):
                text = body["contents"][0]["parts"][0]["text"]
                if stub.fail_text and stub.fail_text in text:
                    return self._send(429, {"error": {"code": 429, "message": "quota",
                                                      "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                                   "retryDelay": "30s"}]}})
                data, mime = stub.audio or (_pcm(), "audio/L16;codec=pcm;rate=24000")
                out = {"candidates": [{"content": {"parts": [
                    {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}]}}]}
                return self._send(200, out)
            nxt = stub.scripts.pop(0) if len(stub.scripts) > 1 else stub.scripts[0]
            if isinstance(nxt, tuple):
                return self._send(nxt[0], nxt[1])
            out = {"candidates": [{"content": {"parts": [{"text": json.dumps(nxt)}]}}]}
            self._send(200, out)

        def _send(self, code, obj):
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def fast_retry(monkeypatch):
    """The real retry loop, without its backoff sleeps.

    It forwards every argument instead of copying _first_ok's signature. It used to copy it, and twice
    today a new keyword on _first_ok turned both tests in this file into a TypeError on a tree whose
    other 400 tests were green - the first time with `attempts`, the second with `notice`. A stub that
    forwards cannot fall behind the thing it stands in for; one that mirrors has to be edited every time.
    """
    real = gemini._first_ok
    monkeypatch.setattr(gemini, "_first_ok",
                        lambda *a, **k: real(*a, **{**k, "sleep": lambda s: None}))


@pytest.fixture
def stub(monkeypatch):
    s = Stub()
    srv = _make_server(s)
    monkeypatch.setattr(gemini, "BASE", f"http://127.0.0.1:{srv.server_address[1]}/v1beta/models/")
    monkeypatch.setattr(gemini, "MODELS_URL", f"http://127.0.0.1:{srv.server_address[1]}/v1beta/models")
    gemini._COOL.clear()
    yield s
    srv.shutdown()
    srv.server_close()


def test_the_base_url_can_be_pointed_at_a_stub_from_the_environment():
    """The hook this whole file rests on: GEXO_GEMINI_BASE really does replace the host."""
    env = dict(os.environ, GEXO_GEMINI_BASE="http://127.0.0.1:9/v1beta/models/")
    out = subprocess.run([sys.executable, "-c", "from gexocreator.core import gemini; print(gemini.BASE)"],
                         capture_output=True, text=True, env=env, cwd=os.path.dirname(os.path.dirname(__file__)))
    assert out.stdout.strip() == "http://127.0.0.1:9/v1beta/models/", out.stderr[-400:]


def test_a_script_arrives_over_http_and_is_parsed_into_scenes(stub):
    b = GeminiBackend("test-key")
    d = b.script("فكرة", "ar", "informative", 2)
    assert [s["title"] for s in d["scenes"]] == ["أسرع", "أبسط"]
    call = stub.calls[0]
    assert call["key"] == "test-key", "the key did not travel in the x-goog-api-key header"
    assert ":generateContent" in call["path"] and call["path"].startswith("/v1beta/models/")
    assert "فكرة" in call["body"]["contents"][0]["parts"][0]["text"], "the topic never reached the model"
    assert call["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_a_bad_hook_is_retried_once_and_the_retry_says_what_was_wrong(stub):
    stub.scripts = [GREETING, GOOD]
    p = Project(idea="السرعة", lang="ar")
    p.hook_first = True
    stage_script(p, GeminiBackend("k"), 2)
    assert len(stub.calls) == 2, f"{len(stub.calls)} script calls; the bad hook should have been retried once"
    note = stub.calls[1]["body"]["contents"][0]["parts"][0]["text"]
    assert "rejected" in note and "greeting" in note, "the retry prompt does not say what was wrong"
    assert p.hook == GOOD["hook"], f"kept hook {p.hook!r}"


def test_two_bad_hooks_fall_back_to_the_opening_line_instead_of_failing(stub):
    stub.scripts = [GREETING]
    p = Project(idea="السرعة", lang="ar")
    p.hook_first = True
    stage_script(p, GeminiBackend("k"), 2)
    assert len(stub.calls) == 2, "the retry did not happen"
    assert p.hook and p.scenes[0].narration.startswith(p.hook), f"hook {p.hook!r} is not the narration's opening"


def test_tts_writes_a_mono_24k_wav_and_reports_the_trimmed_duration(stub, tmp_path):
    out = str(tmp_path / "s.wav")
    dur = GeminiBackend("k").tts("كلمة أخرى هنا", "Kore", out)
    with wave.open(out) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, RATE)
        assert abs(w.getnframes() / RATE - dur) < 1e-6, "the reported duration is not the file's"
    voiced = 3 * BURST + 2 * GAP + 2 * PAD
    assert abs(dur - voiced) < 0.05, f"duration {dur:.2f}s; the three bursts plus padding are {voiced:.2f}s"
    body = stub.calls[0]["body"]
    assert body["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert body["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Kore"


def test_captions_land_on_the_voiced_bursts_of_that_audio(stub, tmp_path):
    """The caption timing reads the wav the client just wrote: every word must sit over speech."""
    from gexocreator.video.render import LEAD, read_wav, word_timing_audio
    out = str(tmp_path / "s.wav")
    GeminiBackend("k").tts("واحد اثنان ثلاثة", "Kore", out)
    samples = read_wav(out)
    timed = word_timing_audio("واحد اثنان ثلاثة", LEAD, samples)
    assert len(timed) == 3
    sr = 24000
    for w, a, b in timed:
        seg = samples[int((a - LEAD) * sr):int((b - LEAD) * sr)]
        voiced = float((np.abs(seg) > 0.01).mean())
        assert voiced > 0.4, f"word {w!r} at {a - LEAD:.2f}-{b - LEAD:.2f}s sits over {voiced:.0%} speech"
    for w, a, b in timed:
        head = samples[int((a - LEAD) * sr):int((a - LEAD) * sr) + int(0.06 * sr)]
        assert (np.abs(head) > 0.01).any(), f"word {w!r} starts at {a - LEAD:.2f}s, which is silence"
    assert [round(t[1], 2) for t in timed] == sorted(round(t[1], 2) for t in timed), "the highlight goes backwards"
    last_burst = 3 * BURST + 2 * GAP + 2 * PAD - PAD - BURST
    assert timed[-1][2] > last_burst, f"the last word ends at {timed[-1][2] - LEAD:.2f}s, before the last burst"


def test_a_quota_error_carries_the_wait_the_api_asked_for(stub):
    stub.scripts = [(429, {"error": {"code": 429, "details": [{"retryDelay": "7s"}]}})]
    with pytest.raises(gemini.QuotaError) as e:
        gemini._post("m", "k", {"contents": []})
    assert e.value.retry_after == 7.0
    assert classify(e.value) == "quota_wait"
    msg = friendly(e.value, "en")
    assert "7 second" in msg and "Retry" in msg, msg
    assert "7" in friendly(e.value, "ar"), "the Arabic message dropped the wait"


def test_a_rejected_key_is_retried_on_no_model_and_reads_as_a_key_problem(stub):
    stub.scripts = [(401, {"error": {"code": 401, "message": "API key not valid"}})]
    with pytest.raises(gemini.GeminiError) as e:
        GeminiBackend("bad").script("x", "en", "informative", 2)
    assert len(stub.calls) == 1, f"a 401 was retried {len(stub.calls)} times; a bad key cannot come good"
    assert classify(e.value) == "key"
    assert "Settings" in friendly(e.value, "en")


def test_the_whole_pipeline_runs_on_the_live_client_and_marks_the_project_as_gemini(stub, tmp_path):
    """script -> voice -> video through GeminiBackend against the stub. A real mp4, and the project is
    tagged 'gemini', not 'stand-in', so it can never be mistaken for demo output."""
    os.environ["GEXO_X264_PRESET"] = "ultrafast"
    p = Project(idea="السرعة", lang="ar", aspect="9:16")
    p.hook_first = False
    b = GeminiBackend("k")
    stage_script(p, b, 2)
    stage_voice(p, b, str(tmp_path))
    stage_video(p, str(tmp_path))
    assert p.backend == "gemini", f"project tagged {p.backend!r}"
    assert os.path.getsize(p.video_path) > 10000
    assert all(abs(s.duration - (3 * BURST + 2 * GAP + 2 * PAD)) < 0.05 for s in p.scenes)
    assert len(stub.calls) == 1 + 2, f"{len(stub.calls)} calls: expected one script and two voices"


def _wav_bytes(pcm, rate=RATE, channels=1, width=2):
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels); w.setsampwidth(width); w.setframerate(rate); w.writeframes(pcm)
    return buf.getvalue()


VOICED = 3 * BURST + 2 * GAP + 2 * PAD


def test_a_wav_container_from_a_unary_tts_call_is_not_wrapped_in_a_second_header(stub, tmp_path):
    """Gemini 3.8 TTS answers a unary request with a whole WAV file (RIFF header included), earlier models
    answer with headerless PCM. Wrapping the first in another header plays the 44 header bytes as a click
    and hides the leading silence from the trim, which then keeps it and pulls every caption early."""
    from gexocreator.video.render import read_wav
    raw, wrapped = str(tmp_path / "raw.wav"), str(tmp_path / "wrapped.wav")
    stub.audio = (_pcm(), "audio/L16;codec=pcm;rate=24000")
    GeminiBackend("k").tts("نص", "Kore", raw)
    stub.audio = (_wav_bytes(_pcm()), "audio/wav")
    dur = GeminiBackend("k").tts("نص", "Kore", wrapped)
    assert open(raw, "rb").read() == open(wrapped, "rb").read(), "the WAV body was wrapped again instead of read"
    head = read_wav(wrapped)[:int(0.005 * RATE)]
    assert np.abs(head).max() < 0.05, f"the first samples peak at {np.abs(head).max():.2f}: the header is played as a click"
    assert abs(dur - VOICED) < 0.05, f"duration {dur:.2f}s against {VOICED:.2f}s"


def test_the_sample_rate_comes_from_the_mime_type(stub, tmp_path):
    out = str(tmp_path / "s.wav")
    stub.audio = (_pcm(rate=16000), "audio/L16;codec=pcm;rate=16000")
    dur = GeminiBackend("k").tts("نص", "Kore", out)
    with wave.open(out) as w:
        assert w.getframerate() == 16000, f"written at {w.getframerate()} Hz"
    assert abs(dur - VOICED) < 0.05, f"duration {dur:.2f}s against {VOICED:.2f}s at 16 kHz"


def test_a_stereo_wav_is_mixed_down_to_one_channel(stub, tmp_path):
    left = _pcm()
    inter = b"".join(left[i:i + 2] + left[i:i + 2] for i in range(0, len(left), 2))
    out = str(tmp_path / "s.wav")
    stub.audio = (_wav_bytes(inter, channels=2), "audio/wav")
    dur = GeminiBackend("k").tts("نص", "Kore", out)
    with wave.open(out) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
    assert abs(dur - VOICED) < 0.05, f"duration {dur:.2f}s against {VOICED:.2f}s"


def test_the_model_list_comes_from_the_key_when_it_can_be_asked(stub):
    """The hardcoded list is a seed: a key that has 3.6 but not 3.8 must not spend a 404 on 3.8 first."""
    stub.models = ["gemini-3.6-flash", "gemini-3.8-flash-tts"]
    GeminiBackend("k").script("x", "en", "informative", 2)
    assert len(stub.calls) == 1, f"{len(stub.calls)} generate calls; the key's own list was not used"
    assert "gemini-3.6-flash" in stub.calls[0]["path"], stub.calls[0]["path"]


def test_a_listing_that_fails_falls_back_to_the_seed_list(stub):
    stub.list_code = 500
    GeminiBackend("k").script("x", "en", "informative", 2)
    assert "gemini-3.8-flash" in stub.calls[0]["path"], stub.calls[0]["path"]


def test_the_listing_is_asked_for_once_per_backend(stub):
    b = GeminiBackend("k")
    b.script("x", "en", "informative", 2)
    b.script("y", "en", "informative", 2)
    assert stub.list_calls == 1, f"listModels was asked {stub.list_calls} times"


def _tts_texts(stub):
    return [c["body"]["contents"][0]["parts"][0]["text"] for c in stub.calls
            if (c["body"].get("generationConfig") or {}).get("responseModalities")]


def _voiced(seq, narration):
    return sum(1 for t in seq if t == narration)


@pytest.fixture
def app_backend(monkeypatch):
    """get_backend() as the app calls it, pointed at the stub's key."""
    from gexocreator.core import config
    monkeypatch.setattr(config, "get_secret", lambda k: "test-key" if k == "gemini_key" else None)
    monkeypatch.setattr(config, "load_settings", lambda: {})


def test_a_quota_failure_mid_run_then_retry_resumes_without_re_voicing(stub, tmp_path, fast_retry, app_backend, monkeypatch):
    """The thing that happened to him tonight. Scene 1 voices, scene 2 hits a 429, the run stops with the
    quota message; Retry on the saved project must not pay for scene 1 again."""
    from gexocreator.core.pipeline import run_all
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    stub.scripts = [GOOD]
    p = Project(idea="السرعة", lang="ar", aspect="9:16")
    p.hook_first = False
    s0, s1 = GOOD["scenes"][0]["narration"], GOOD["scenes"][1]["narration"]
    stub.fail_text = s1[:18]
    with pytest.raises(gemini.QuotaError):
        run_all(p, str(tmp_path), demo=False, n_scenes=2)
    first = _tts_texts(stub)
    assert _voiced(first, s0) == 1, f"scene 1 was voiced {_voiced(first, s0)} times before the failure"
    assert _voiced(first, s1) >= 1, "scene 2 never reached the API"

    stub.fail_text = ""
    # the app's resume path: the file on disk, which is named from the project's title now
    p2 = Project.load(str(next(tmp_path.glob("*.json"))))
    assert p2.stage == "script" and p2.scenes[0].audio_path and not p2.scenes[1].audio_path
    run_all(p2, str(tmp_path), demo=False, n_scenes=2)
    second = _tts_texts(stub)[len(first):]
    assert _voiced(second, s0) == 0, f"the retry voiced scene 1 again {_voiced(second, s0)} times"
    assert _voiced(second, s1) == 1, f"scene 2 was voiced {_voiced(second, s1)} times on the retry"
    assert os.path.getsize(p2.video_path) > 10000, "the retry produced no video"


def test_without_the_voice_cache_the_retry_does_pay_again(stub, tmp_path, fast_retry, app_backend):
    """The control for the test above: it is the cache that saves the re-billing, not luck."""
    import shutil
    from gexocreator.core.pipeline import CACHE, stage_script, stage_voice
    b = GeminiBackend("test-key")
    p = Project(idea="السرعة", lang="ar")
    p.hook_first = False
    stage_script(p, b, 2)
    s0, s1 = GOOD["scenes"][0]["narration"], GOOD["scenes"][1]["narration"]
    stub.fail_text = s1[:18]
    with pytest.raises(gemini.QuotaError):
        stage_voice(p, b, str(tmp_path))
    stub.fail_text = ""
    cache = os.path.join(str(tmp_path), CACHE)
    assert os.path.isdir(cache) and os.listdir(cache), "the first pass left no cache, so there was nothing to lose"
    shutil.rmtree(cache, ignore_errors=True)
    before = len(_tts_texts(stub))
    stage_voice(p, b, str(tmp_path))
    again = _tts_texts(stub)[before:]
    assert _voiced(again, s0) == 1, "with no cache scene 1 should be voiced again; this is the cost of losing it"


def test_changing_one_line_re_voices_only_that_scene(stub, app_backend):
    """His case: quota dies at scene 4, he edits a line in scene 1, presses Retry. The cache is keyed on
    the narration text, so only the edited scene is paid for again."""
    import tempfile
    from gexocreator.core.pipeline import stage_script, stage_voice
    wd = tempfile.mkdtemp()
    b = GeminiBackend("test-key")
    p = stage_script(Project(idea="السرعة", lang="ar"), b, 3)
    p.hook_first = False
    stage_voice(p, b, wd)
    before = len(_tts_texts(stub))
    p.scenes[0].narration += " وكلمة أخيرة"
    stage_voice(p, b, wd)
    again = _tts_texts(stub)[before:]
    assert len(again) == 1, f"{len(again)} scenes were voiced again; only the edited one changed"
    assert again[0] == p.scenes[0].narration, "the re-voiced text is not the edited line"


def test_a_pinned_voice_survives_a_default_change_and_a_switch_re_voices_everything(stub, app_backend):
    """The voice is pinned per project, so a different default model in Settings must not re-voice it:
    one video has one narrator. A deliberate switch - the project's own model - re-voices every line,
    because the cache is keyed on the model that spoke."""
    import tempfile
    from gexocreator.core.pipeline import stage_script, stage_voice
    wd = tempfile.mkdtemp()
    p = stage_script(Project(idea="السرعة", lang="ar"), GeminiBackend("test-key"), 2)
    p.hook_first = False
    stage_voice(p, GeminiBackend("test-key"), wd)
    assert p.voice_model, "the first run did not pin a voice model"
    before = len(_tts_texts(stub))
    stage_voice(p, GeminiBackend("test-key", tts_model="gemini-2.5-flash-preview-tts"), wd)
    assert len(_tts_texts(stub)) == before, "a different default model must not re-voice a pinned project"
    p.voice_model = "gemini-2.5-flash-preview-tts"
    stage_voice(p, GeminiBackend("test-key", tts_model="gemini-2.5-flash-preview-tts"), wd)
    again = _tts_texts(stub)[before:]
    assert len(again) == len(p.scenes), f"{len(again)} of {len(p.scenes)} scenes re-voiced after the project's model changed"
