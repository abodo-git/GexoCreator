"""البطاقة العربية في ثلاث حالات أخرى: الصوتان منتهيان، ونموذج مسحوب، وشاشة قصيرة.

Split out of test_ar_card.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import json
import os

import pytest

from .harness import seed_project
from .ar_card_stubs import (MODELS, QUOTA, GONE, _Stub, _serve, _serving,  # noqa: F401
                            stub, quota_stub, gone_stub, _on_screen, _assert_line, _assert_button, _seed)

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
