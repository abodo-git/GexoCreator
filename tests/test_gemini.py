"""Key check used by the Settings 'test key' button."""
import json

import pytest
from gexocreator.core import gemini


class _Resp:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_list_models_returns_short_names(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["key"] = req.headers.get("X-goog-api-key") or req.headers.get("x-goog-api-key")
        return _Resp({"models": [{"name": "models/gemini-3.5-flash"}, {"name": "models/gemini-3.8-flash-tts"}, {}]})

    monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
    assert gemini.list_models(" k-1 ") == ["gemini-3.5-flash", "gemini-3.8-flash-tts"]
    assert seen["url"].endswith("/v1beta/models") and seen["key"] == "k-1"


def test_list_models_rejects_a_bad_key(monkeypatch):
    import urllib.error

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
    try:
        gemini.list_models("nope")
    except gemini.GeminiError as e:
        assert "HTTP 403" in str(e)
    else:
        raise AssertionError("expected GeminiError")


def test_the_script_has_the_number_of_scenes_the_form_asked_for(monkeypatch):
    """Measured on a real call: asked for 2, the model answered 3, and the form's count field did nothing."""
    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps({
        "title": "t", "caption": "c", "hashtags": [], "hook": "h",
        "scenes": [{"title": f"s{i}", "narration": "n", "bullets": []} for i in range(3)]})}]}}]}

    def fake_post(model, key, body, timeout=20):
        return reply

    monkeypatch.setattr(gemini, "_post", fake_post)
    b = gemini.GeminiBackend("k")
    b._live = (["gemini-3.8-flash"], ["gemini-3.8-flash-tts"])   # skip the model listing
    assert len(b.script("idea", "ar", "warm", n_scenes=2)["scenes"]) == 2
    assert len(b.script("idea", "ar", "warm", n_scenes=5)["scenes"]) == 3   # a short answer is left alone


def test_a_pinned_voice_never_falls_back_to_another_model(monkeypatch):
    """Measured on the free tier: ten requests a day on 3.8, then every later line came back in 3.1's
    voice. One video must not have two narrators, so a pinned model that answers 429 raises."""
    tried = []

    def fake_post(model, key, body, timeout=20):
        tried.append(model)
        if model == "gemini-3.8-flash-tts":
            raise gemini.QuotaError("HTTP 429: quota generate_content_free_tier_requests, limit 10", 1550.0)
        return {"candidates": [{"content": {"parts": [{"inlineData": {"data": "", "mimeType": "audio/L16;rate=24000"}}]}}],
                "usageMetadata": {"candidatesTokenCount": 1}}

    monkeypatch.setattr(gemini, "_post", fake_post)
    b = gemini.GeminiBackend("k", tts_model="gemini-3.8-flash-tts")
    b._live = (["gemini-3.8-flash"], ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview"])
    b.pin_voice("gemini-3.8-flash-tts")
    with pytest.raises(gemini.QuotaError) as e:
        b.tts("نص", "Kore", "/tmp/pinned.wav")
    assert e.value.retry_after == 1550.0          # the wait the API asked for reaches the caller
    assert tried == ["gemini-3.8-flash-tts"]      # it did not try the cheaper-looking fallback
    assert b.tts_tag == "gemini-3.8-flash-tts"


def test_a_429_carries_the_model_and_the_daily_limit_it_names(monkeypatch):
    """The body of a real 429 (2026-12-06) names the model and the cap. The app reads both instead of
    guessing, and the rate-limits page publishes no per-model daily cap for the TTS models."""
    body = (b'{\n  "error": {\n    "code": 429,\n    "message": "You exceeded your current quota. '
            b'\\n* Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, '
            b'limit: 10, model: gemini-3.8-flash-tts, description: Generate content requests per day limit '
            b'exceeded on Free Tier.",\n    "status": "RESOURCE_EXHAUSTED",\n    "details": [{"@type": '
            b'"type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "1550s"}]\n  }\n}')

    def fake_urlopen(req, timeout=None):
        raise gemini.urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, _Body(body))

    class _Body:
        def __init__(self, b):
            self.b = b

        def read(self, n=None):
            return self.b

        def close(self):
            # HTTPError subclasses a temporary-file closer whose __del__ calls file.close(); without this
            # the interpreter logs an ignored AttributeError at collection time and the file's summary
            # line carries a warning that has nothing to do with the test.
            pass

    monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(gemini.QuotaError) as e:
        gemini._post("gemini-3.8-flash-tts", "k", {"contents": []})
    assert (e.value.limit, e.value.model) == (10, "gemini-3.8-flash-tts")
    assert e.value.retry_after == 1550.0


def test_the_wait_is_read_from_the_message_when_the_details_are_cut_off():
    """We keep 600 characters of the body, which often cuts the details array but not this sentence."""
    assert gemini._wait("Please retry in 25m50.382579552s.") == 1550.382579552
    assert gemini._wait('"retryDelay": "1550s"') == 1550.0
    assert gemini._wait("no wait here") is None


def test_a_model_that_refuses_is_recorded_with_the_reason_it_gave(monkeypatch):
    """A run came out on gemini-3.6-flash while the setting asked for 3.8, and nothing anywhere said why:
    the refusal text was thrown away and only the answering model was kept. The reason is the answer to
    the only question that matters here, so it is kept beside the model that answered."""
    def fake_post(model, key, body, timeout=20):
        if model == "gemini-3.8-flash":
            raise gemini.GeminiError("HTTP 404: models/gemini-3.8-flash is not found for API version v1beta")
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({
            "title": "t", "caption": "c", "hashtags": [],
            "scenes": [{"title": "s", "narration": "n", "bullets": []}]})}]}}],
            "usageMetadata": {"candidatesTokenCount": 7}}

    monkeypatch.setattr(gemini, "_post", fake_post)
    monkeypatch.setattr(gemini, "_COOL", {})
    b = gemini.GeminiBackend("k", text_model="gemini-3.8-flash")
    b._live = (["gemini-3.8-flash", "gemini-3.6-flash"], ["gemini-3.8-flash-tts"])
    b.script("idea", "en", "warm", n_scenes=1)
    assert b.last_usage["model"] == "gemini-3.6-flash", b.last_usage      # who answered
    att = b.last_usage["attempts"]
    assert [a["model"] for a in att] == ["gemini-3.8-flash", "gemini-3.6-flash"], att
    assert "not found" in att[0]["reason"] and "wall" in att[0]
    # the answering call is recorded too, with its wall time: the fast call's time was the one thing
    # missing when the timeout question came up, and a floor is not a distribution
    assert att[1].get("ok") is True and "wall" in att[1]
    assert b.last_usage["wall_s"] == att[1]["wall"]


def test_every_refusal_is_kept_and_travels_on_the_error(monkeypatch):
    """When no model answers, the reasons must not be lost with the call: the caller that gives up is the
    one that has to tell the user what each model said."""
    monkeypatch.setattr(gemini, "_COOL", {})
    attempts = []

    def call(m):
        raise gemini.GeminiError(f"HTTP 503: {m} is busy")

    with pytest.raises(gemini.GeminiError) as e:
        gemini._first_ok(["gemini-3.8-flash", "gemini-3.6-flash"], call, rounds=2,
                         sleep=lambda s: None, attempts=attempts)
    assert len(attempts) == 4, attempts                                    # two models, two rounds
    assert {a["model"] for a in attempts} == {"gemini-3.8-flash", "gemini-3.6-flash"}
    assert all("busy" in a["reason"] for a in attempts), attempts
    assert e.value.attempts == attempts                                    # the failure carries them


def test_a_slow_model_is_recorded_as_slow_not_as_a_network_fault(monkeypatch):
    """Measured 2026-12-06: the same script call that answered in seconds did not answer in 55 s under
    load, twice. A timeout is not a broken connection: it is a busy model, and the fallback must say so,
    or the attempts record tells the user to check his network when the model was simply slow."""
    import urllib.request

    def slow(req, timeout=None):
        raise TimeoutError("The read operation timed out")

    monkeypatch.setattr(gemini.urllib.request, "urlopen", slow)
    with pytest.raises(gemini.GeminiError) as e:
        gemini._post("gemini-3.8-flash", "k", {"contents": []}, timeout=20)
    msg = str(e.value)
    assert "timed out after 20s" in msg and "gemini-3.8-flash" in msg, msg
    assert not msg.startswith("network:"), msg
    assert any(x in msg for x in gemini.RETRYABLE), "a timeout must still fall back to the next model"


def test_a_timeout_on_the_first_model_is_kept_in_the_attempts_with_its_reason(monkeypatch):
    """End to end through script(): 3.8 times out, 3.6 answers, and last_usage says which and why."""
    import urllib.request

    class _Resp:
        def __init__(self, body):
            self.body = json.dumps(body).encode()

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps({
        "title": "t", "caption": "c", "hashtags": [],
        "scenes": [{"title": "s", "narration": "n", "bullets": []}]})}]}}],
        "usageMetadata": {"candidatesTokenCount": 5}}

    def fake_urlopen(req, timeout=None):
        if "gemini-3.8-flash:" in req.full_url:
            raise TimeoutError("The read operation timed out")
        return _Resp(reply)

    monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(gemini, "_COOL", {})
    b = gemini.GeminiBackend("k", text_model="gemini-3.8-flash")
    b._live = (["gemini-3.8-flash", "gemini-3.6-flash"], ["gemini-3.8-flash-tts"])
    b.script("idea", "en", "warm", n_scenes=1)
    assert b.last_usage["model"] == "gemini-3.6-flash", b.last_usage
    att = b.last_usage["attempts"]
    assert att[0]["model"] == "gemini-3.8-flash" and "timed out after 20s" in att[0]["reason"], att


def test_the_walk_has_a_total_budget_not_just_a_per_call_timeout(monkeypatch):
    """Six models over three rounds at a 20 s timeout is six minutes of a screen that looks frozen. The
    walk stops when its budget is spent and raises with everything it tried, so the worst case is stated
    and short instead of multiplying."""
    monkeypatch.setattr(gemini, "_COOL", {})
    attempts = []
    now = [0.0]

    def clock():                     # 30 s per call, so the 90 s budget is spent after three
        return now[0]

    def call(m):
        now[0] += 30
        raise gemini.GeminiError(f"HTTP 503: {m} is busy")

    with pytest.raises(gemini.GeminiError) as e:
        gemini._first_ok([f"m{i}" for i in range(6)], call, rounds=3, sleep=lambda s: now.__setitem__(0, now[0] + s),
                         attempts=attempts, budget=90.0, clock=clock)
    assert len(attempts) == 3, attempts            # not 18: the budget stopped it
    assert "gave up after 90s" in str(e.value), str(e.value)
    assert "timed out" in str(e.value), "must still map to the busy message, not to 'something went wrong'"
    assert e.value.attempts == attempts


def test_a_fallback_is_announced_while_it_happens(monkeypatch):
    """The screen has to be able to say which model was refused, why, and what is being tried now -
    the moment it happens, not after."""
    monkeypatch.setattr(gemini, "_COOL", {})
    seen = []

    def fake_post(model, key, body, timeout=20):
        if model == "gemini-3.8-flash":
            raise gemini.GeminiError("HTTP 503: This model is currently experiencing high demand.")
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({
            "title": "t", "caption": "c", "hashtags": [],
            "scenes": [{"title": "s", "narration": "n", "bullets": []}]})}]}}],
            "usageMetadata": {"candidatesTokenCount": 5}}

    monkeypatch.setattr(gemini, "_post", fake_post)
    b = gemini.GeminiBackend("k", text_model="gemini-3.8-flash", on_fallback=lambda *a: seen.append(a))
    b._live = (["gemini-3.8-flash", "gemini-3.6-flash"], ["gemini-3.8-flash-tts"])
    b.script("idea", "en", "warm", n_scenes=1)
    assert len(seen) == 1, seen
    model, reason, nxt = seen[0]
    assert model == "gemini-3.8-flash" and "high demand" in reason and nxt == "gemini-3.6-flash", seen
