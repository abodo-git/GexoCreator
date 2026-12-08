"""صوت انتهى حده اليوم: التشغيل لا يبدأ، والبطاقة تقول متى يعود، ولا يُستهلك طلب.

The refusal names the reset; forgetting it means spending another request to learn the same thing. On a
project pinned to that voice, Continue must not reach the pipeline at all - so the stub here counts POSTs
and the assertion is that there are none.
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
POSTS = []


class _Counting(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(MODELS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        POSTS.append(self.path)
        body = json.dumps({"error": {"code": 500, "message": "the guard should have stopped this"}}).encode()
        self.send_response(500)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def counting_stub(monkeypatch):
    POSTS.clear()
    srv = HTTPServer(("127.0.0.1", 0), _Counting)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


def test_a_spent_voice_does_not_start_a_run_and_says_when_it_returns(app_factory, counting_stub):
    import time as _t
    voice = "gemini-3.8-flash-tts"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        # the refusal from earlier today, remembered across the restart that would otherwise forget it
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: _t.time() + 3600}}, f)
        return seed_project(home, title="Spent voice project", stage="script", voice_model=voice)

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Spent voice project")
    a.click_label("Continue")
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]

    a.page.wait_for_timeout(1200)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:900])
    assert POSTS == [], f"the run reached the API on a voice that is spent: {POSTS}"
    assert "comes back at" in texts.lower(), texts
    assert "Would switch to" in texts, texts
    assert "gemini-3.8-flash-lite-tts" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Retry" not in buttons, buttons      # the guard refuses before any request, so Retry is a no-op
    a.shot("/downloads/spent_voice_360.png")


def test_an_empty_project_does_not_print_a_zero_cost(app_factory, counting_stub):
    """مشروع بلا سطور: البطاقة كانت تقول "Switch: 0 requests, every line."، وهو سطر يتناقض مع نفسه.
    السطر الصادق أن التحويل لا يعيد تسجيل شيء بعد، والزر يبقى لأنه يفتح التشغيل الآن."""
    import time as _t
    voice = "gemini-3.8-flash-tts"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: _t.time() + 3600}}, f)
        p = seed_project(home, title="Empty project", stage="script", voice_model=voice)
        from gexocreator.core.project import Project
        proj = Project.load(p)
        proj.scenes = []
        proj.save(p)
        return p

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Empty project")
    a.click_label("Continue")
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]

    a.page.wait_for_timeout(1200)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:900])
    assert POSTS == [], f"the run reached the API on a voice that is spent: {POSTS}"
    assert "0 requests" not in texts, texts
    assert "no lines yet" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Switch voice model" in buttons, buttons
    a.shot("/downloads/empty_switch_360.png")
