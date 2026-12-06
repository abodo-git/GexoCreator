"""A spent daily voice quota, on the real screen.

The free tier allows ten requests a day on the newest voice model. When a project hits that, the app has
to offer the one honest choice it has: wait for the allowance to come back, or switch the whole project to
the other model and re-record every line in one voice - with the cost of that switch printed next to the
button, because twelve requests against a cap of ten is not a choice, it is a second wall.

The app is pointed at a stub that answers every voice call with the 429 a real key produced on 2026-12-06,
so the wording, the request count and the reset time are read on pixels without spending anything.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from .harness import seed_project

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
                     {"name": "models/gemini-3.1-flash-tts-preview"}]}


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


@pytest.fixture
def stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


@pytest.mark.parametrize("w,h", [(360, 800), (1440, 900)])
def test_the_quota_card_says_what_a_switch_costs(app_factory, stub, w, h):
    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        p = seed_project(home, title="Quota project", stage="script",
                         voice_model="gemini-3.8-flash-tts")
        # twelve lines: the number that decides whether the other model's cap can take the switch
        from gexocreator.core.project import Project, Scene
        proj = Project.load(p)
        proj.scenes = [Scene(title=f"S{i}", narration=f"سطر رقم {i}", duration=0) for i in range(12)]
        proj.save(p)
        return p

    a = app_factory(seed=seed, size={"width": w, "height": h})
    a.click_label("Quota project")
    assert a.wait_for_text("stopped before its video"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("daily limit for this key is used up", timeout=40), a.texts()[:600]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:1200])
    assert "Would switch to" in texts, texts      # the id never appears bare
    assert "12 requests" in texts, texts
    assert "gemini-3.1-flash-tts-preview" in texts, texts
    assert "not published" in texts, texts          # 3.1 has never refused here, so its cap is unknown
    assert "Switch voice model" in texts, texts
    # the label has to fit one line at 360: the model is named in the line above the button
    btn = next(n for n in a.nodes() if n["label"] == "Switch voice model")
    assert btn["h"] <= 56, f"the switch button is {btn['h']}px tall at {w}px wide, so its label wrapped"
    a.shot(f"/downloads/quota_switch_{w}.png")
