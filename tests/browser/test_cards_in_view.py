"""البطاقات الأخرى على شاشة قصيرة: الفعل موجود داخل الشاشة، لا على بُعد تمريرة واحدة.

القاعدة التي أمسكت زر المشكلة عند y=675 في 600 بكسل تنطبق على كل بطاقة لها فعل، لا على بطاقة الفشل وحدها.
هنا تُقاس بطاقتان أخريان عند 360×600: بطاقة المتابعة (زرها "متابعة") ولافتة التصيير التجريبي (نصها كامل
داخل الشاشة). القياس على مستطيل العنصر داخل الشاشة، لا على أن تمريراً ما حدث.
"""
import pytest

from .harness import seed_project

W, H = 360, 600


def _boxes(a, needle):
    return [n for n in a.nodes() if needle in (n["label"] or "") and n["w"] > 0 and n["h"] > 0]


def _inside(box, w=W, h=H):
    return box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["w"] <= w and box["y"] + box["h"] <= h


def test_the_resume_card_puts_continue_inside_a_short_screen(app_factory):
    """بطاقة المتابعة أول ما يُفتح المشروع، وفعلها الوحيد زر "متابعة": إن خرج من الشاشة صار المشروع
    محبوساً خلف تمريرة لا يقولها شيء."""
    a = app_factory(seed=lambda home: seed_project(home, title="Resume card", stage="script"),
                    lang="ar", size={"width": W, "height": H})
    a.click_label("Resume card")
    assert a.wait_for_text("متابعة", timeout=20), a.texts()[:500]
    a.page.wait_for_timeout(1200)
    btns = [n for n in a.nodes(role="button") if n["label"].strip() == "متابعة"]
    assert btns, [n["label"] for n in a.nodes(role="button")]
    b = btns[0]
    assert _inside(b), f"زر المتابعة خارج الشاشة: x={b['x']} y={b['y']} w={b['w']} h={b['h']} في {W}x{H}"
    a.shot("/downloads/resume_card_360x600.png")


def test_the_stand_in_notice_is_whole_inside_a_short_screen(app_factory):
    """لافتة التصيير التجريبي أطول نص في التطبيق، وتجلس أعلى شاشة النشر: إن خرجت من شاشة 600 فقد
    قرأ المستخدم نصف الجملة التي تقول إن الناتج ليس حقيقياً."""
    from gexocreator.core.i18n import t
    full = t("ar", "stand_in_help")
    a = app_factory(seed=lambda home: seed_project(home, title="Stand-in short", with_video=True,
                                                   backend="stand-in"),
                    lang="ar", size={"width": W, "height": H})
    a.click_label("Stand-in short")
    a.page.wait_for_timeout(1200)
    a.click_label("النشر")
    a.page.wait_for_timeout(1500)
    assert full in a.texts(), a.texts()[:600]
    found = sorted(_boxes(a, "تصيير تجريبي"), key=lambda n: n["w"] * n["h"])
    assert found, [(n["label"][:30], n["w"], n["h"]) for n in a.nodes() if n["label"]][:16]
    box = found[0]
    assert _inside(box), f"لافتة التصيير التجريبي خارج شاشة {W}x{H}: {box}"
    a.shot("/downloads/stand_in_360x600.png")
