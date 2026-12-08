"""البطاقة العربية على الشاشة: لم تُقرأ على بكسلات قبل الآن.

الواجهة العربية تُبنى من نفس الشيفرة، لكن كل سطر فيها أطول أو أقصر من الإنجليزي، والسطر الذي يلتف
يترك كلمة وحيدة في آخره ويُخرج الزر من الشاشة. هذا الاختبار يفتح بطاقة الصوت المنتهي بالعربية عند 360
ويقيس: كل سطر عرض في سطر واحد، والزر داخل الشاشة.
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


def test_the_arabic_spent_voice_card_fits_at_360(app_factory, stub):
    import time as _t
    voice = "gemini-3.8-flash-tts"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "ar", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: _t.time() + 3600}}, f)
        return seed_project(home, title="مشروع صوت منتهي", stage="script", voice_model=voice)

    a = app_factory(seed=seed, lang="ar", size={"width": 360, "height": 800})
    a.click_label("مشروع صوت منتهي")
    a.click_label("متابعة")
    assert a.wait_for_text("لا طلبات متبقية", timeout=40) or a.wait_for_text("التحويل إلى", timeout=10), \
        a.texts()[:600]

    a.page.wait_for_timeout(1500)
    nodes = [n for n in a.nodes() if n["label"]]
    texts = " ".join(n["label"] for n in nodes)
    print("\nSCREEN:", texts[:1200])
    print("\nLABELS:", [(n["label"][:40], n["h"]) for n in nodes][:40])
    # كل سطر عرض حاضر بالضبط كما هو في القاموس، وعلى سطر واحد: سطر ملتف يقارب ضعف ارتفاع سطر واحد،
    # وغياب السطر يجعل أي قياس عليه بلا معنى، فلا يُمرَّر الاختبار بلا سطور.
    from gexocreator.core.errors import ERR
    words = ERR["ar"]
    lines = [words["switch_lead"], "gemini-3.8-flash-lite-tts", words["switch_cost_one"],
             words["switch_cap_unknown"], words["switch_maybe_has_one"]]
    # معرّف الموديل يصل محاطاً بمحارف العزل ثنائي الاتجاه (U+2066/U+2069) ليبقى لاتينياً سليماً
    # داخل سطر عربي؛ تُنزع هنا قبل المطابقة، وإلا قاس الاختبار محارف التحكم لا السطر.
    clean = lambda s: s.strip().strip("\u2066\u2069\u200e\u200f")
    by_label = {clean(n["label"]): n for n in nodes}
    for line in lines:
        assert line in by_label, f"سطر عرض غائب عن الشاشة: {line!r} — {list(by_label)[:20]}"
        assert by_label[line]["h"] <= 26, f"سطر عرض ملتف ({by_label[line]['h']}px): {line!r}"
    btn = next((n for n in a.nodes(role="button") if "تحويل" in n["label"]), None)
    assert btn, [n["label"] for n in a.nodes(role="button")]
    assert btn["h"] <= 56, f"زر التحويل {btn['h']}px، أي أن نصه التف"
    assert btn["y"] + btn["h"] <= 800, f"الزر خارج الشاشة: y={btn['y']} h={btn['h']}"
    a.shot("/downloads/ar_spent_voice_360.png")


# ---------------------------------------------------------------------------------------------------
# بقية البطاقات بالعربية: كل واحدة تُقاس بنفس الطريقة، بالسطور من قاموس النسخ لا من نص مكتوب هنا.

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


def test_the_arabic_quota_card_fits_at_360(app_factory, quota_stub):
    """كل الأصوات منتهية اليوم: البطاقة تقول متى تعود الحصة، ولا تعرض تحويلاً إلى صوت منتهٍ، وتُدخل سطرها في 360.

    هذه حالة المفتاح الحقيقية: الصوتان المسموحان انتهت طلبتهما في اليوم نفسه. البطاقة كانت تطبع استثناءً
    داخلياً بالإنجليزية داخل شاشة عربية، وبعد إصلاح النص كانت تعرض «التحويل إلى» صوتٍ منتهٍ بالفعل - زر
    يصطدم بنفس الجدار الذي أُنشئ التحويل لتفاديه."""
    from gexocreator.core.errors import ERR
    from gexocreator.core.gemini import TTS_FALLBACKS

    w = ERR["ar"]
    lead = w["spent_voice"].split("{")[0].strip()

    # لا حجز مسبق: الستَب يرد على كل صوت بأن الحصة اليومية انتهت، فيمشي التشغيل من صوت إلى آخر بنفسه
    # وينتهي عند آخر صوت منتهٍ. هذا هو الطريق الذي كان يطبع الاستثناء الداخلي على البطاقة، لا الحجز
    # المسبق الذي يرفض قبل أي طلب.
    def seed(home):
        return _seed(home, "مشروع حصة", TTS_FALLBACKS[0], bench=False)

    a = app_factory(seed=seed, lang="ar", size={"width": 360, "height": 800})
    a.click_label("مشروع حصة")
    a.click_label("متابعة")
    assert a.wait_for_text(lead, timeout=45), a.texts()[:600]
    a.page.wait_for_timeout(1200)
    print("\nSCREEN:", " | ".join(n["label"] for n in a.nodes() if n["label"])[:1200])

    labels = {n["label"].strip().strip("\u2066\u2069\u200e\u200f"): n for n in a.nodes() if n["label"]}
    text = " ".join(labels)
    # ما يقوله الكاشف: لا تحويل إلى صوت منتهٍ، ولا نص داخلي
    assert w["switch_lead"] not in text, f"عُرض تحويل إلى صوت منتهٍ اليوم: {text[:400]}"
    assert not any("تحويل" in b for b in [n["label"] for n in a.nodes(role="button")]), \
        [n["label"] for n in a.nodes(role="button")]
    assert "no voice model" not in text.lower(), text[:400]
    assert "RuntimeError" not in text, text[:400]
    # والسطر نفسه في سطر واحد عند 360: سطر ملتف يقارب ضعف ارتفاع السطر الواحد
    line = next((k for k in labels if k.startswith(lead)), None)
    assert line, f"سطر الحصة غائب: {list(labels)[:20]}"
    assert labels[line]["h"] <= 26, f"سطر الحصة ملتف ({labels[line]['h']}px): {line!r}"
    a.shot("/downloads/ar_quota_card_360.png")



def test_the_arabic_quota_card_fits_at_360_when_both_voices_are_spent(app_factory, quota_stub):
    """حين يكون الصوتان منتهيين قبل بدء التشغيل: البطاقة تقول متى تعود الحصة، ولا تحمل نصاً داخلياً.

    هذا طريق الحارس الذي يرفض قبل أي طلب، وهو غير طريق سلسلة الأصوات في الاختبار السابق: هنا لا يُجرَّب
    صوت أصلاً. الحارس كان يطبع نص الاستثناء الداخلي بالإنجليزية على بطاقة عربية."""
    import time as _t

    from gexocreator.core.errors import ERR
    from gexocreator.core.gemini import TTS_FALLBACKS

    w = ERR["ar"]
    lead = w["spent_voice"].split("{")[0].strip()

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "ar", "text_model": "", "tts_model": "",
                       "tts_bench": {m: _t.time() + 3600 for m in TTS_FALLBACKS}}, f)
        return seed_project(home, title="مشروع حصة", stage="script", voice_model=TTS_FALLBACKS[0])

    a = app_factory(seed=seed, lang="ar", size={"width": 360, "height": 800})
    a.click_label("مشروع حصة")
    a.click_label("متابعة")
    assert a.wait_for_text(lead, timeout=45), a.texts()[:600]
    a.page.wait_for_timeout(1200)

    labels = {n["label"].strip().strip("\u2066\u2069\u200e\u200f"): n for n in a.nodes() if n["label"]}
    text = " ".join(labels)
    assert w["switch_lead"] not in text, f"عُرض تحويل إلى صوت منتهٍ اليوم: {text[:400]}"
    assert "no voice model" not in text.lower(), text[:400]
    assert "RuntimeError" not in text, text[:400]
    line = next((k for k in labels if k.startswith(lead)), None)
    assert line, f"سطر الحصة غائب: {list(labels)[:20]}"
    assert labels[line]["h"] <= 26, f"سطر الحصة ملتف ({labels[line]['h']}px): {line!r}"
    a.shot("/downloads/ar_quota_card_both_spent_360.png")

def test_the_arabic_retired_voice_card_fits_at_360(app_factory, gone_stub):
    """نموذج صوت مسحوب بالعربية: الجملة لا تسمّي الصوت، والاسم في سطر العرض، والتحويل أول زر."""
    from gexocreator.core.errors import ERR
    from gexocreator.core.gemini import other_tts_model
    # النموذج المعروض يُقرأ من الدالة التي تعرضه، لا من قائمة ثابتة هنا: المشروع المثبّت على صوت
    # مسحوب يُقترح له أول صوت حي في السلسلة، وهو ليس الثاني في القائمة.
    other, w = other_tts_model("gemini-2.5-flash-preview-tts"), ERR["ar"]

    a = app_factory(seed=lambda home: _seed(home, "مشروع مسحوب", "gemini-2.5-flash-preview-tts", bench=False),
                    lang="ar", size={"width": 360, "height": 800})
    a.click_label("مشروع مسحوب")
    a.click_label("متابعة")
    assert a.wait_for_text(w["switch_lead"], timeout=45), a.texts()[:600]
    a.page.wait_for_timeout(1500)
    print("\nSCREEN:", " | ".join(n["label"] for n in a.nodes() if n["label"])[:1400])

    for line in [w["switch_lead"], other, w["switch_cost"].format(n=12),
                 w["switch_cap_unknown"], w["switch_maybe_has_one"]]:
        _assert_line(a, line)
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "إعادة المحاولة" not in buttons, buttons   # نموذج مسحوب: إعادة المحاولة تعود بنفس 404
    _assert_button(a, "تحويل")
    a.shot("/downloads/ar_retired_voice_360.png")


def test_the_arabic_spent_voice_card_puts_its_action_inside_a_short_screen(app_factory, stub):
    """نفس الخاصية التي أمسكت الزر عند y=675 في 600 بكسل، بالعربية: بطاقة عربية أطول من الإنجليزية
    (جملة الانتظار وسطور العرض كلها عربية)، فقد يخرج فعلها من شاشة 600 حتى بعد تمرير البطاقة."""
    H = 600
    a = app_factory(seed=lambda home: _seed(home, "مشروع قصير", "gemini-3.8-flash-tts", lines=1),
                    lang="ar", size={"width": 360, "height": H})
    a.click_label("مشروع قصير")
    a.click_label("متابعة")
    assert a.wait_for_text("التحويل إلى", timeout=45), a.texts()[:600]
    a.page.wait_for_timeout(1600)          # التمرير مهمة بتأخير 0.35 ثانية
    btns = [n for n in a.nodes(role="button") if "تحويل" in n["label"]]
    assert btns, [n["label"] for n in a.nodes(role="button")]
    b = btns[0]
    print("\nBUTTON:", b)
    assert b["y"] >= 0 and b["y"] + b["h"] <= H, (
        f"زر التحويل خارج شاشة {H}px: y={b['y']} h={b['h']} — البطاقة العربية لا تُدخل فعلها في الشاشة")
    a.shot("/downloads/ar_card_360x600.png")
