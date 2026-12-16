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
    words = {"ar": ("المزيد", "فتح المجلد", "تعذر فتحه", "إغلاق"),
             "en": ("More", "Open folder", "Could not open it", "Close")}[lang]
    # the menu is opened by its own button, then the item is picked from the popup. This test used to click
    # the row by its leading word, which only reached the menu's action because the row's label began with
    # the menu button's name and the click opened the project, whose screen carries the same words.
    a.open_row_menu("A project that loads", words[1])
    # the wait is the assertion: the dialog is there when the sentence it must carry is on the screen
    assert a.wait_for_text(words[2], timeout=15), (
        f"the app never said it could not open the file: {a.texts()[:400]}")
    shot = a.shot(f"/downloads/open_failed_{lang}{w}.png",
                  proves=f"the could-not-open dialog with the file's path, at {w} in {lang}")
    texts = a.texts()
    assert words[2] in texts, (
        f"the app said nothing when the opener failed, so the file is unreachable: {texts[:400]}; frame {shot}")
    # the path is the reason the dialog exists, so the test reads it back off the screen. It is a selectable
    # Text, which on its own never reaches the semantics tree; the Semantics wrapper gives it a label.
    ns = a.nodes()
    paths = [n for n in ns if n["label"].startswith("/") and "projects" in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert paths, (f"the dialog never says which file it means, so a screen reader cannot read the path: "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(paths, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the path runs past the {w}px viewport instead of wrapping inside the dialog: {box}; frame {shot}")
    copy = {"ar": "نسخ المسار", "en": "Copy path"}[lang]
    buttons = [n for n in ns if n["label"] == copy and n["w"] > 0]
    assert buttons, (f"the dialog has no one-tap way to copy the path it is showing: {texts[:400]}; frame {shot}")
    cb = buttons[0]
    assert 0 <= cb["x"] and cb["x"] + cb["w"] <= w and cb["y"] + cb["h"] <= h, (
        f"the copy button is outside the {w}x{h} screen: {cb}; frame {shot}")
    # a copy button that does nothing when tapped is worse than no button: tap it and look for the app's
    # own confirmation, which only appears after the clipboard service accepted the text
    a.click_label(copy)
    said = {"ar": "تم نسخ المسار", "en": "Path copied"}[lang]
    a.wait_for_text(said, timeout=10)
    assert said in a.texts(), (
        f"tapping {copy!r} said nothing, so the path was not copied: {a.texts()[:400]}; frame {shot}")
    a.click_label(words[3])
    # gone is a state to wait for, not a duration to wait out
    assert a.wait_for_text_gone(words[2], timeout=15), (
        f"the dialog is still up: {a.texts()[:400]}")
    assert words[2] not in a.texts(), (
        f"the dialog's own Close button did not dismiss it: {a.texts()[:400]}; frame {shot}")

    # the sentence that explains the dialog is the longest line in it - 77 characters in Arabic - and it is
    # what turns "could not open it" into something the user can act on. Asserted whole, because a clipped
    # explanation is worse than none: it looks like it said something.
    help_line = {"ar": 'لا يوجد على هذا الجهاز ما يفتحه. الملف في المسار أدناه: انسخه ثم افتحه بنفسك.', "en": 'Nothing on this machine could open it. The file is at the path below; copy it and open it yourself.'}[lang]
    assert help_line in texts, (
        f"the dialog says the file could not be opened but never says what to do: {texts[:600]}; frame {shot}")
    helps = [n for n in ns if help_line in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert helps, (f"no box carries the help sentence; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    hbox = min(helps, key=lambda n: n["w"] * n["h"])
    assert hbox["x"] >= 0 and hbox["x"] + hbox["w"] <= w, (
        f"the help sentence runs past the {w}px viewport: {hbox}; frame {shot}")
    assert hbox["y"] + hbox["h"] <= h, (
        f"the help sentence is below the bottom of the {h}px screen: {hbox}; frame {shot}")
