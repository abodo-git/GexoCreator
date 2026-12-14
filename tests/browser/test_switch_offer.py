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

import pytest

from .harness import seed_project
from .quota_stubs import OTHER, stub, slow_stub  # noqa: F401  (fixtures are used by name)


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
