"""The stubs and fixtures the quota-card tests share.

Split out of test_switch_offer.py on 2026-12-14: that file measured 107.7s for seven tests, over the
runner's 95s measure cap, so the browser gate could never size it and could never close. Nothing here
asserts anything; every assertion stayed in the test files, and the runner's split record is checked
against the ids each part was cut from.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from gexocreator.core.gemini import TTS_FALLBACKS

# The model the card offers to switch to, read from the chain rather than pinned here: these tests
# carried gemini-3.1-flash-tts-preview by hand and went red when it left the chain for its
# 2026-12-18 shutdown date, which measured the constant instead of the card.
OTHER = TTS_FALLBACKS[1]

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
        body = json.dumps(QUOTA).encode()
        self.send_response(429)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class _SlowStub(_Stub):
    """Answers after three seconds, so the run is still in flight when the screen is read. A stub that
    answers at once ends the run before the card can be looked at, and then the card is gone for a
    reason nobody chose - the failure re-rendered the screen, not the press clearing it."""

    def do_POST(self):
        import time as _t
        _t.sleep(3)
        _Stub.do_POST(self)


@pytest.fixture
def slow_stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _SlowStub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


@pytest.fixture
def stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


GONE = {"error": {"code": 404, "message": "models/gemini-2.5-flash-preview-tts is not found for API "
                                          "version v1beta", "status": "NOT_FOUND"}}


class _GoneStub(_Stub):
    """The retired preview: the project recorded its voice with it, and the name is gone."""

    def do_POST(self):
        body = json.dumps(GONE).encode()
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def gone_stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _GoneStub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()



TEXT_GONE = {"error": {"code": 404, "message": "models/gemini-3.8-flash is not found for API version "
                                               "v1beta", "status": "NOT_FOUND"}}


class _TextGoneStub(_Stub):
    """The model that writes the script is gone. No voice to re-record, so no offer - only a direction."""

    def do_POST(self):
        body = json.dumps(TEXT_GONE).encode()
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def text_gone_stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _TextGoneStub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


