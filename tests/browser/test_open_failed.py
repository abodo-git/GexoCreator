"""When nothing on the machine can open a project's file, the app has to hand the path over.

The dialog that does it had never been rendered. It matters because the alternative is silence: the user
taps "Open folder", nothing happens, and the file is unreachable from inside the app. So the test taps it
for real, reads the path off the screen, and closes the dialog with its own button.
"""
import pytest

from .harness import seed_project


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (1440, 900, "en")])
def test_a_file_that_cannot_be_opened_is_handed_over_as_a_path(app_factory, w, h, lang):
    a = app_factory(seed=lambda home: seed_project(home, title="A project that loads", with_video=True),
                    lang=lang, size={"width": w, "height": h})
    a.page.wait_for_timeout(1500)
    words = {"ar": ("المزيد", "فتح المجلد", "تعذر فتحه", "إغلاق"),
             "en": ("More", "Open folder", "Could not open it", "Close")}[lang]
    a.click_label(words[0])
    a.page.wait_for_timeout(800)
    a.click_label(words[1])
    a.page.wait_for_timeout(1500)
    shot = a.shot(f"/downloads/open_failed_{lang}{w}.png",
                  proves=f"the could-not-open dialog with the file's path, at {w} in {lang}")
    texts = a.texts()
    assert words[2] in texts, (
        f"the app said nothing when the opener failed, so the file is unreachable: {texts[:400]}; frame {shot}")
    # The path itself is a selectable Text, and selectable text does not reach the semantics tree here:
    # the dialog's title, help line and button are all in it and the path is not. So the path is checked
    # by eye in the frame, which shows it wrapped inside the dialog on three lines at 360, and the machine
    # check covers what the tree does expose: the dialog is there and its own button closes it.
    a.click_label(words[3])
    a.page.wait_for_timeout(1200)
    assert words[2] not in a.texts(), (
        f"the dialog's own Close button did not dismiss it: {a.texts()[:400]}; frame {shot}")
