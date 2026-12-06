"""One home for the API key: the app's own store, mode 0600, and no copy anywhere else.

A decrypted key once sat on disk in the sandbox because an agent command copied it out of a password
store. The product did not do that, and these tests keep it that way: nothing under gexocreator/ may
reach for a credential store, the key must not travel in a URL, and it must not land in a log line."""
from __future__ import annotations
import io
import json
import logging
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "gexocreator"
KEY = "AIzaSyTEST-not-a-real-key-0123456789"
STORE_MARKERS = (".vault", "vault write-file", "onepassword", "op read", "find-generic-password")


def test_no_module_reaches_for_a_credential_store():
    hits = [f"{f.relative_to(ROOT)}: {m}" for f in sorted(PKG.rglob("*.py"))
            for m in STORE_MARKERS if m in f.read_text(encoding="utf-8", errors="ignore")]
    assert not hits, f"the package reaches outside its own store for a secret: {hits}"


def test_the_key_is_stored_private_and_read_back(tmp_path, monkeypatch):
    from gexocreator.core import config
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    monkeypatch.setattr(config, "_keyring", lambda: None)     # the file path, not a system keyring
    config.set_secret("gemini_api_key", KEY)
    p = tmp_path / "secrets" / "gemini_api_key"
    assert p.read_text().strip() == KEY
    assert oct(p.stat().st_mode & 0o777) == "0o600", "the key file is readable by other users"
    assert config.get_secret("gemini_api_key") == KEY


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_the_key_travels_in_a_header_and_never_in_a_log_line(monkeypatch, caplog):
    from gexocreator.core import gemini
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        return _Resp(json.dumps({"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}).encode())

    monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
    with caplog.at_level(logging.DEBUG):
        gemini._post("gemini-2.5-flash", KEY, {"contents": []})
    assert seen["headers"].get("x-goog-api-key") == KEY, "the key is not being sent where the API expects it"
    assert KEY not in seen["url"], "the key is in the request URL, where every proxy log keeps a copy"
    assert KEY not in caplog.text, "the key reached a log line"


def test_a_failed_call_does_not_echo_the_key(monkeypatch):
    from gexocreator.core import gemini

    def boom(req, timeout=None):
        raise gemini.urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(b'{"error":"bad"}'))

    monkeypatch.setattr(gemini.urllib.request, "urlopen", boom)
    with pytest.raises(gemini.GeminiError) as e:
        gemini._post("gemini-2.5-flash", KEY, {"contents": []})
    assert KEY not in str(e.value), "an error message carries the key into whatever shows the error"
