"""The resume card describes the state before the press, and leaves when the press lands.

"عايزه يقول: هذا المشروع توقف قبل الفيديو، ومعه زر Continue. بعد الضغط يصير الوصف غير صحيح - المشروع يعمل
الآن - فبقاء البطاقة يقول للشخص إن ضغطته لم تُسجَّل، وزرها ما زال حياً فوق تشغيل جارٍ، وضغطته الثانية
تبدأ تشغيلاً ثانياً للمشروع نفسه.

Measured 2026-12-14 at 360 (/downloads/card_stale_red_360.png): with the run in flight ("Writing script
0% · 0% of the work") the card above it still said "This project stopped before its video" with its
Continue live. The same defect as the problem card fixed in 682a82d, in the same view, and worse: two
runs of one project write the same file.
"""
import os

from .harness import seed_project
from .quota_stubs import slow_stub  # noqa: F401  (the stub answers in 3s, so the run is in flight at the read)


def test_continue_takes_its_resume_card_off_the_screen(app_factory, slow_stub):
    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        return seed_project(home, stage="script", title="Stopped project")

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Stopped project")
    hint = "stopped before its video"
    assert a.wait_for_text(hint), f"no resume card: {a.texts()[:400]}"
    a.click_label("Continue")
    a.page.wait_for_timeout(1200)

    labels = [n["label"] for n in a.nodes() if n["label"]]
    # the run has to be in flight for this to measure the press: a run that already ended re-renders the
    # screen and takes the card with it, which would pass without the press clearing anything
    assert any("Writing script" in x for x in labels), f"the run was not in flight at the read: {labels[:30]}"
    assert not any(hint in x for x in labels), \
        f"the resume card is still on the screen while the run it started is in flight: {labels[:30]}"
    assert not any(x == "Continue" for x in labels), \
        f"the Continue button is still on the screen during the run it started: {labels[:30]}"
