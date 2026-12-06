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
