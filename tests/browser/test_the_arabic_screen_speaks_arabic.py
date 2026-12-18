"""An Arabic screen is Arabic all the way through, not Arabic with English controls left in it.

Measured 2026-12-18: every Arabic browser test so far checks a card or a sentence, not the screen itself. A
person whose whole app is in Arabic meets the first screen, the form and the project view before he meets any
card - and a single English control there ("Generate video", "Scenes", "Tone") is the thing he has to guess at,
because the app never taught him those words.

So this walks the screens an Arabic user actually sees and refuses any English control label on them. Words a
person typed (a project title, an idea) are his own and are not the app's business.
"""
import json
import os

ENGLISH = ["New project", "Generate video", "Settings", "Projects", "Scenes", "Tone", "Aspect ratio",
           "Voice", "Music", "Publish", "Save", "Continue", "Writing script", "Recording voice",
           "Rendering video", "More", "Duplicate", "Delete", "Play",
           # the project view's own words, where the platform rows live
           "Edit scenes", "Export pack", "Link account", "Not linked", "Manual only", "Schedule",
           "Post caption", "No video yet"]


def _seed_ar(home):
    os.makedirs(os.path.join(home, "projects"), exist_ok=True)
    with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
        json.dump({"ui_lang": "ar", "text_model": "", "tts_model": ""}, f)
    return None


def _leftover(a):
    text = a.texts()
    return [w for w in ENGLISH if w in text]


def test_the_first_screen_an_arabic_reader_meets_has_no_english_controls(app_factory):
    a = app_factory(seed=_seed_ar, lang="ar")
    a.page.wait_for_timeout(800)
    left = _leftover(a)
    assert not left, f"English controls on the Arabic first screen: {left} - the screen reads: {a.texts()[:400]}"


def test_the_new_project_form_has_no_english_controls(app_factory):
    a = app_factory(seed=_seed_ar, lang="ar")
    a.click_label("مشروع جديد", exact=True)
    a.page.wait_for_timeout(800)
    a.shot("/downloads/ar-form.png", proves="the new-project form in Arabic")
    left = _leftover(a)
    assert not left, f"English controls on the Arabic form: {left} - the form reads: {a.texts()[:600]}"


def test_the_project_view_has_no_english_controls(app_factory):
    from .harness import seed_project

    def seed(home):
        _seed_ar(home)
        return seed_project(home, title="مشروع عربي", stage="script")

    a = app_factory(seed=seed, lang="ar")
    a.click_label("المشاريع", exact=True)
    a.page.wait_for_timeout(600)
    a.click_label("مشروع عربي", exact=False)
    a.page.wait_for_timeout(1500)
    left = _leftover(a)
    assert not left, f"English controls on the Arabic project view: {left} - the view reads: {a.texts()[:800]}"
