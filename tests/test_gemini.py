"""Key check used by the Settings 'test key' button."""
import json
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
