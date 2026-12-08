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

from gexocreator.core.gemini import TTS_FALLBACKS

from .harness import seed_project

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
    assert OTHER in texts, texts
    assert "not published" in texts, texts          # 3.1 has never refused here, so its cap is unknown
    assert "Switch voice model" in texts, texts
    # the label has to fit one line at 360: the model is named in the line above the button
    btn = next(n for n in a.nodes() if n["label"] == "Switch voice model")
    assert btn["h"] <= 56, f"the switch button is {btn['h']}px tall at {w}px wide, so its label wrapped"
    a.shot(f"/downloads/quota_switch_{w}.png")


def test_no_switch_button_when_the_other_model_cannot_take_the_lines(app_factory, stub):
    """The offer must not be a trap. With a ten-a-day allowance and a twelve-line project, accepting the
    switch would record ten lines, fail on the eleventh and leave one project in two voices. So the card
    says the other model cannot do it today and there is no button to press - read on pixels, because the
    sentence and the button are two separate controls and the sentence alone is not the promise."""
    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_caps": {OTHER: 10}}, f)
        p = seed_project(home, title="Tight project", stage="script",
                         voice_model="gemini-3.8-flash-tts")
        from gexocreator.core.project import Project, Scene
        proj = Project.load(p)
        proj.scenes = [Scene(title=f"S{i}", narration=f"line {i}", duration=0) for i in range(12)]
        proj.save(p)
        return p

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Tight project")
    assert a.wait_for_text("stopped before its video"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("daily limit for this key is used up", timeout=40), a.texts()[:600]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:1200])
    assert "allows 10 requests a day and this project has 12 lines" in texts, texts
    assert OTHER in texts, texts
    buttons = a.nodes(role="button")
    print("\nBUTTONS:", [(n["label"], n["h"]) for n in buttons])
    assert not any(n["label"] == "Switch voice model" for n in buttons), \
        "a switch button was offered for a model that cannot record the whole project"
    # and no nameless button either: an OutlinedButton with an empty caption still renders, and a tap
    # on it would start the switch the sentence just refused
    assert not [n for n in buttons if not n["label"].strip()], "a button with no name was left on the card"
    a.shot("/downloads/switch_wont_fit_360.png")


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


def test_a_project_recorded_with_a_retired_voice_still_opens_and_gets_the_offer(app_factory, gone_stub):
    """The preview left the chain, not the app. A project that recorded its voice with it must open, keep
    the model it recorded, and reach the same card as any retired voice: the name, the reason, and the one
    honest way out - switch the whole project to the model that still exists."""
    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        return seed_project(home, title="Old voice project", stage="script",
                            voice_model="gemini-2.5-flash-preview-tts")

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Old voice project")
    assert a.wait_for_text("Old voice project"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("stopped before its video", timeout=40), a.texts()[:600]
    a.click_label("Continue")
    assert a.wait_for_text("no longer", timeout=40), a.texts()[:800]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:1200])
    assert "gemini-2.5-flash-preview-tts" in texts, texts
    assert "Would switch to" in texts, texts
    assert "gemini-3.8-flash-tts" in texts, texts
    assert "Switch voice model" in texts, texts
    a.shot("/downloads/retired_voice_project_360.png")
