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
