"""موديل النص المنتهي: البطاقة تعرض موديل نص آخر، والضغط عليه يكتب السيناريو من جديد بموديل آخر فعلاً.

الفرق عن تحويل الصوت: هنا لا يُعاد تسجيل شيء أولاً، بل يُكتب النص من جديد، فالصياغة تختلف - والبطاقة
تقول ذلك في السطر الملاصق للزر. والثمن طلب للنص ثم كل سطر بصوت جديد، لأن ذاكرة الصوت مفتاحها نص السطر.
"""
import pytest

from gexocreator.core.errors import ERR
from gexocreator.core.gemini import TEXT_FALLBACKS
from tests.test_live_client import GOOD, Stub, _make_server

from .harness import seed_project

QUOTA = {
    "error": {
        "code": 429,
        "message": ("You exceeded your current quota.\n* Quota exceeded for metric: "
                    "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
                    "limit: 20, model: gemini-3.8-flash, description: Generate content requests per day "
                    "limit exceeded on Free Tier. Please retry in 25m50s."),
        "status": "RESOURCE_EXHAUSTED",
    }
}
SPENT = TEXT_FALLBACKS[0]


def _run(app_factory, scripts):
    stub = Stub()
    stub.scripts = scripts
    srv = _make_server(stub)
    port = srv.server_address[1]
    a = app_factory(lang="en", size={"width": 360, "height": 800}, env_extra={
        "GEXO_GEMINI_KEY": "stub-key",
        "GEXO_GEMINI_BASE": f"http://127.0.0.1:{port}/v1beta/models/",
        "GEXO_GEMINI_MODELS_URL": f"http://127.0.0.1:{port}/v1beta/models",
    }, seed=lambda home: seed_project(home, title="Spent writer"))
    a.click_label("Spent writer")
    a.click_label("Continue")
    return a, stub


def test_a_spent_writer_offers_another_and_the_press_writes_the_script_again(app_factory):
    a, stub = _run(app_factory, [(429, QUOTA), GOOD])
    assert a.wait_for_text("Would switch to", timeout=45), a.texts()[:700]
    a.page.wait_for_timeout(1400)
    w = ERR["en"]
    texts = a.texts()
    other = next(m for m in TEXT_FALLBACKS if m != SPENT)
    print("\nSCREEN:", texts[:900])
    assert other in texts, texts
    # المشروع المزروع فيه سطر واحد، فالفاتورة: طلب للنص + طلب لذلك السطر
    assert w["text_switch_cost_lines"].format(n=2) in texts, texts
    assert w["text_switch_regen"] in texts, texts
    # سطر العاقبة ملاصق للزر: لا شيء بعده إلا الأزرار
    labels = [n["label"].strip() for n in a.nodes() if n["label"]]
    assert labels.index(w["text_switch_regen"]) < labels.index(w["text_switch_button"]), labels

    btn = next(n for n in a.nodes(role="button") if n["label"].strip() == w["text_switch_button"])
    print("\nLABEL BOX:", btn["label"], "w=", btn["w"], "h=", btn["h"], "y=", btn["y"])
    # نفس خاصية البطاقات الأخرى: الفعل داخل الشاشة وفوق شريط التنقل، لا تحته
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n["y"] for n in a.nodes() if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(navs)
    assert btn["h"] <= 56, f"the switch label wrapped: h={btn['h']}"
    assert btn["y"] + btn["h"] <= nav_top, (
        f"the switch button is under the bottom bar: y={btn['y']} h={btn['h']}, bar top {nav_top}")
    before = len(stub.calls)
    assert a.click_label(w["text_switch_button"], exact=True), "no switch button on the card"
    a.page.wait_for_timeout(2500)
    after = [c["path"] for c in stub.calls[before:]]
    print("\nCALLS AFTER:", after)
    assert after, "pressing the switch re-ran nothing"
    models = [p.split("/models/")[-1].split(":")[0] for p in after]
    assert other in models, models
    assert SPENT not in models, f"the switch asked the spent writer again: {models}"
    a.shot("/downloads/text_switch_360.png")


def test_a_spent_writer_with_no_live_alternative_gets_no_button(app_factory):
    """كل موديلات النص الأخرى مستهلكة اليوم: لا زر، لأن الزر يقود إلى موديل منتهٍ آخر - نفس العيب بقناع آخر."""
    import json
    import os
    import time as _t

    stub = Stub()
    stub.scripts = [(429, QUOTA), GOOD]
    srv = _make_server(stub)
    port = srv.server_address[1]

    def seed(home):
        spent = {m: _t.time() + 3600 for m in TEXT_FALLBACKS}      # كلها منتهية اليوم
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "", "tts_bench": spent}, f)
        return seed_project(home, title="No writer left")

    a = app_factory(lang="en", size={"width": 360, "height": 600}, env_extra={
        "GEXO_GEMINI_KEY": "stub-key",
        "GEXO_GEMINI_BASE": f"http://127.0.0.1:{port}/v1beta/models/",
        "GEXO_GEMINI_MODELS_URL": f"http://127.0.0.1:{port}/v1beta/models",
    }, seed=seed)
    a.click_label("No writer left")
    a.click_label("Continue")
    assert a.wait_for_text("daily limit for this key is used up", timeout=45), a.texts()[:700]
    assert a.wait_for_text("chosen in Settings", timeout=15), a.texts()[:900]
    a.page.wait_for_timeout(1200)
    texts = a.texts()
    buttons = [n["label"] for n in a.nodes(role="button")]
    print("\nBUTTONS:", buttons)
    assert ERR["en"]["text_switch_button"] not in buttons, (
        f"a switch was offered with no live writer to switch to: {buttons}")
    assert "Would switch to" not in texts, texts
    # البطاقة لم تعد تحمل باباً ثانياً إلى الإعدادات: زرها كان يفتح نفس الشاشة التي يفتحها الشريط
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n for n in a.nodes() if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(n["y"] for n in navs)
    settings = [n for n in a.nodes() if n["label"].strip() == "Settings" and n["h"] > 0]
    print("\nSETTINGS NODES:", [(n["x"], n["y"], n["w"], n["h"]) for n in settings])
    assert len(settings) == 1, f"the card still carries a second door to Settings: {settings}"
    assert settings[0]["y"] >= nav_top - 1, settings
    # وسطر الموت نفسه داخل الشاشة وفوق الشريط، لا على بُعد تمريرة
    line = [n for n in a.nodes() if "chosen in Settings" in (n["label"] or "") and n["w"] > 0 and n["h"] > 0]
    assert line, [n["label"][:40] for n in a.nodes() if n["label"]][:24]
    # أصغر عقدة تحمل الجملة، لا الحاوية التي تحمل الشاشة كلها: تلك ليست قياس السطر
    box = sorted(line, key=lambda n: n["w"] * n["h"])[0]
    print("\nLINE BOX:", box["x"], box["y"], box["w"], box["h"], "bar top", nav_top)
    assert box["y"] + box["h"] <= nav_top, (
        f"the dead-end line is under the bottom bar: y={box['y']} h={box['h']}, bar top {nav_top}")
    assert box["y"] >= 0 and box["y"] + box["h"] <= 600, box
    a.shot("/downloads/text_dead_end_360x600.png")
