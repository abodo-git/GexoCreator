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


@pytest.mark.parametrize("w,h", [(360, 800), (1440, 900)])
def test_the_quota_card_says_what_a_switch_costs(app_factory, stub, w, h):
    """الصوت الحالي منتهٍ والآخر ما زال متاحاً: البطاقة تقول متى تعود الحصة وتعرض التحويل بثمنه.

    الحالة التي لا يبقى فيها تحويل - الصوتان منتهيان - بطاقتها أخرى: تقول إن الطلبات تعود غداً ولا
    تعرض تحويلاً إلى صوت منتهٍ. هذا الاختبار يقيس الحالة التي يوجد فيها خيار، وهي الحالة التي يوجد
    من أجلها سطر الثمن."""

    def seed(home):
        import time as _t
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        # الصوت الحالي وحده منتهٍ اليوم، فالآخر ما زال خياراً حقيقياً
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_bench": {"gemini-3.8-flash-tts": _t.time() + 3600}}, f)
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
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]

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
        import time as _t
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        # الصوت الحالي منتهٍ، والآخر سعته 10 أسطر والمشروع 12: البطاقة التي تُقاس هي بطاقة الصوت
        # المنتهي مع سبب رفض التحويل. الحالة التي يُرفض فيها كل صوت تنتهي ببطاقة أخرى بلا تحويل أصلاً.
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_caps": {OTHER: 10},
                       "tts_bench": {"gemini-3.8-flash-tts": _t.time() + 3600}}, f)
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
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]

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
    assert "no longer available" in texts.lower(), texts
    # one id, one place: the sentence stopped spelling the id after it broke mid-word at 360px, and the
    # offer line below carries the model the switch would move to
    assert "gemini-2.5-flash-preview-tts" not in texts, texts
    assert "Would switch to" in texts, texts
    assert "gemini-3.8-flash-tts" in texts, texts
    assert "same wall" not in texts, texts          # nothing on this card mentions a wall
    assert "may have one" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Retry" not in buttons, buttons          # measured failing twice, so it comes off
    card = [x for x in buttons if x in ("Retry", "Switch voice model", "Settings")]
    assert card[:1] == ["Switch voice model"], card  # the only action that resolves the state leads
    a.shot("/downloads/retired_voice_project_360.png")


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


def test_a_retired_text_model_card_names_it_and_points_at_settings(app_factory, text_gone_stub):
    """The case where the app has nothing to offer except a direction: no switch, no Retry, the model
    named, and the way out named as the button is named. Started from the form, because the script is the
    first thing a new project asks for - a seeded project at script stage would 404 on the voice instead."""
    def seed(home):
        # a key, so the run is real work against the stub and not the offline stand-in; no project, so the
        # form is where a new project starts and the script step is the first call made
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    a.type_into(box["x"] + 10, box["y"] + 10, "a topic with no writer")
    assert a.click_label("Generate video", exact=True), "there is no Generate video button"
    assert a.wait_for_text("no longer available", timeout=70), a.texts()[:600]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:900])
    assert "gemini-3.8-flash" in texts, texts
    # الموديل المسحوب: لا زر على البطاقة بعد اليوم، وجملتها هي التي تسمّي المخرج. وزر الإعدادات الذي كان
    # عليها فُتح على نفس الشاشة التي يفتحها الشريط، فلا سياق معه: باب ثانٍ إلى نفس الغرفة ليس مخرجاً.
    assert "Pick another text model in Settings" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Retry" not in buttons, buttons
    assert "Switch voice model" not in buttons, buttons
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n for n in a.nodes() if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(n["y"] for n in navs)
    above = [n for n in a.nodes()
             if n["label"].strip() == "Settings" and n["h"] > 0 and n["y"] < nav_top - 1]
    assert not above, f"the card still carries a second door to Settings: {above}"
    a.shot("/downloads/retired_text_model_360.png")


def test_the_card_puts_its_action_inside_the_viewport_when_it_appears(app_factory, text_gone_stub):
    """The requirement is not that the card is on screen, it is that the card's primary action is: a card
    whose only button sits below the fold is the same dead end one scroll later. At 360x600 the form above
    the card is long enough to push the button out, so this is where the property is stated."""
    H = 600

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")

    a = app_factory(seed=seed, size={"width": 360, "height": H})
    a.click_label("New project", exact=True)
    a.page.evaluate("() => { const t = document.querySelector('textarea'); if (t) t.scrollIntoView({block: 'center'}); }")
    a.page.wait_for_timeout(400)
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    a.type_into(box["x"] + 10, box["y"] + 10, "a topic with no writer")
    assert a.click_label("Generate video", exact=True), "there is no Generate video button"
    assert a.wait_for_text("no longer available", timeout=70), a.texts()[:600]

    a.page.wait_for_timeout(1600)          # the scroll is a task with a delay in it
    nodes = a.nodes()
    # البطاقة بلا زر: المخرج الوحيد الذي تسمّيه جملتها. فالخاصية تُقاس على الجملة نفسها - أصغر عقدة
    # تحملها، لا الحاوية التي تحمل الشاشة كلها - ويجب أن تكون داخل الشاشة وفوق شريط التنقل.
    said = sorted([n for n in nodes if "no longer available" in (n["label"] or "") and n["h"] > 0],
                  key=lambda n: n["w"] * n["h"])[0]
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n for n in nodes if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(n["y"] for n in navs)
    assert said["y"] >= 0 and said["y"] + said["h"] <= min(H, nav_top), (
        f"the card's sentence is outside the viewport or under the bar: y={said['y']} h={said['h']} "
        f"bar top {nav_top} in {H}px")
    a.shot("/downloads/card_action_in_view_360x600.png")


def test_pressing_the_switch_takes_its_card_off_the_screen(app_factory, slow_stub):
    """البطاقة تصف الحالة التي قبل الضغط: صوت منتهٍ اليوم، وتحويل معروض بثمنه. بعد الضغط يصير الوصف
    غير صحيح - المشروع على الصوت الآخر ويعمل - فبقاء البطاقة يقول للشخص إن ضغطته لم تُسجَّل، وزرها
    ما زال حياً فوق تشغيل جارٍ.

    Measured 2026-12-14 at 360 (/downloads/card_after_switch_360.png): after pressing Switch voice
    model the stored model was gemini-3.8-flash-lite-tts and the run had started, and the card was
    still on screen saying «This voice has no requests left today» with the same switch offered."""
    def seed(home):
        import time as _t
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_bench": {"gemini-3.8-flash-tts": _t.time() + 3600}}, f)
        p = seed_project(home, title="Quota project", stage="script",
                         voice_model="gemini-3.8-flash-tts")
        from gexocreator.core.project import Project, Scene
        proj = Project.load(p)
        proj.scenes = [Scene(title=f"S{i}", narration=f"line {i}", duration=0) for i in range(12)]
        proj.save(p)
        return p

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Quota project")
    assert a.wait_for_text("stopped before its video"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]
    a.click_label("Switch voice model")
    a.page.wait_for_timeout(1200)
    labels = [n["label"] for n in a.nodes() if n["label"]]
    # the run has to be in flight for this to measure the press: a run that already ended re-renders the
    # screen and takes the card with it, which would pass this test without the press clearing anything
    assert any("Writing script" in x for x in labels), f"the run was not in flight at the read: {labels[:40]}"
    assert not any("Would switch to" in x for x in labels), \
        f"the card still offers a switch 1.2s after the switch was pressed: {labels[:40]}"
    assert not any(x == "Switch voice model" for x in labels), \
        f"the switch button is still on the screen after the switch: {labels[:40]}"

    # and the press did what it said: hiding a card over a press that did nothing would be worse
    import glob
    from gexocreator.core.project import Project
    f = glob.glob(os.path.join(a.home, "projects", "*.json"))[0]
    assert Project.load(f).voice_model == OTHER, \
        f"the card offered {OTHER} and the project is on {Project.load(f).voice_model}"
