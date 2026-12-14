"""Stubs, fixtures and helpers for the Arabic card tests.

Split out of test_ar_card.py on 2026-12-14, which measured 90.05s for five tests - five seconds under the
runner's 95s cap, so a busy machine put it over. Nothing here asserts anything; every assertion stayed in
the two test files, and their id set is identical to the one the single file collected.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from .harness import seed_project

MODELS = {"models": [{"name": "models/gemini-3.8-flash"},
                     {"name": "models/gemini-3.8-flash-tts"},
                     {"name": "models/gemini-3.8-flash-lite-tts"}]}


class _Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(MODELS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.dumps({"error": {"code": 500, "message": "no call expected"}}).encode()
        self.send_response(500)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


QUOTA = {
    "error": {
        "code": 429,
        "message": ("You exceeded your current quota.\n* Quota exceeded for metric: "
                    "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
                    "limit: 10, model: gemini-3.8-flash-tts, description: Generate content requests per day "
                    "limit exceeded on Free Tier. Please retry in 25m50s."),
        "status": "RESOURCE_EXHAUSTED",
    }
}
GONE = {"error": {"code": 404, "message": "models/gemini-2.5-flash-preview-tts is not found for API "
                                          "version v1beta", "status": "NOT_FOUND"}}


def _serving(reply):
    class _H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(MODELS).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = json.dumps(reply).encode()
            self.send_response(reply["error"]["code"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    return _H


def _serve(monkeypatch, reply):
    srv = HTTPServer(("127.0.0.1", 0), _serving(reply))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    return srv


@pytest.fixture
def quota_stub(monkeypatch):
    srv = _serve(monkeypatch, QUOTA)
    yield srv
    srv.shutdown()


@pytest.fixture
def gone_stub(monkeypatch):
    srv = _serve(monkeypatch, GONE)
    yield srv
    srv.shutdown()


def _on_screen(a):
    """التسميات كما هي على الشاشة، بعد نزع محارف العزل التي تحيط بمعرّف الموديل في سطر عربي."""
    clean = lambda s: s.strip().strip("\u2066\u2069\u200e\u200f")
    return {clean(n["label"]): n for n in a.nodes() if n["label"]}


def _assert_line(a, text):
    got = _on_screen(a)
    assert text in got, f"سطر غائب عن الشاشة: {text!r} — {list(got)[:25]}"
    assert got[text]["h"] <= 26, f"سطر ملتف ({got[text]['h']}px): {text!r}"


def _assert_button(a, contains, height=800):
    btn = next((n for n in a.nodes(role="button") if contains in n["label"]), None)
    assert btn, f"لا زر فيه {contains!r}: {[n['label'] for n in a.nodes(role='button')]}"
    assert btn["h"] <= 56, f"الزر {btn['h']}px، أي أن نصه التف"
    assert btn["y"] + btn["h"] <= height, f"الزر خارج الشاشة: y={btn['y']} h={btn['h']}"
    return btn


def _seed(home, title, voice, bench=True, lines=12):
    import time as _t
    os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
    with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
        f.write("stub-key")
    if bench:
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "ar", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: _t.time() + 3600}}, f)
    p = seed_project(home, title=title, stage="script", voice_model=voice)
    if lines != 1:
        from gexocreator.core.project import Project, Scene
        proj = Project.load(p)
        proj.scenes = [Scene(title=f"م{i}", narration=f"سطر رقم {i}", duration=0) for i in range(lines)]
        proj.save(p)
    return p


