"""بطاقتان عربيتان على الشاشة: الصوت المنتهي، والحصة التي لا تحويل فيها.

Split out of test_ar_card.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import json
import os

import pytest

from .harness import seed_project
from .ar_card_stubs import (MODELS, QUOTA, GONE, _Stub, _serve, _serving,  # noqa: F401
                            stub, quota_stub, gone_stub, _on_screen, _assert_line, _assert_button, _seed)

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



