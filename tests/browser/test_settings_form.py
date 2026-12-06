"""The settings form: one control width per column, and a real gap between the buttons of a row.

Two things were measured off the Arabic frame at 1440 and both were real:

* the language dropdown was 200 wide while every field under it was 420. As the first control in the
  form it set a width nothing below it followed, so the column had two control widths for no reason a
  user can see.
* Save and the Test key button beside it were 7px apart, close enough that the two read as one control.
  Save's own right edge was already on the fields' edge at 1100 - what made it look a few pixels short in
  the frame is a pill's rounded corner next to a square field border, which is exactly the kind of thing a
  raster cannot settle and a rect can.

The invariant is the same in both languages and is written as a property rather than as numbers per
control: every control in the form is the fields' width, the form ends on the column's trailing edge, and
the two buttons of the action row are BTN_GAP apart.
"""
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

W, H = 1440, 900
LEFT, COL = 340, 760
RIGHT = LEFT + COL
FIELD_W = 420          # the form's own measure: a 760-wide input would be a 760-character line
BTN_GAP = 12           # gexocreator/ui/app.py: BTN_GAP

L = {
    "ar": {"settings": "الإعدادات", "save": "حفظ", "test": "اختبار المفتاح"},
    "en": {"settings": "Settings", "save": "Save", "test": "Test key"},
}


def _form_controls(nodes):
    """The controls of the form: everything 48px tall above the action row.

    Fields and the dropdown are all 48 high, which is the one thing they have in common when the labels
    are their own values and the dropdown carries no accessible name.
    """
    return [n for n in nodes if n["h"] == 48 and n["w"] > 100 and n["y"] < 460]


def _measure(app_factory, lang):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang=lang, size={"width": W, "height": H})
    a.page.wait_for_timeout(2000)
    a.click_label(L[lang]["settings"], exact=True)
    a.page.wait_for_timeout(1800)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the settings form was read"
    return a, nodes


def test_the_arabic_settings_form_has_one_control_width_and_a_button_gap(app_factory):
    a, nodes = _measure(app_factory, "ar")
    shot = a.shot("/downloads/settings_ar_1440.png",
                  proves="every control in the Arabic settings form is 420 wide ending at 1100, and Save "
                         "and Test key are 12px apart")

    controls = _form_controls(nodes)
    assert len(controls) >= 6, (
        f"only {len(controls)} controls found in the form: "
        f"{[(n['label'][:20], n['x'], n['w'], n['h']) for n in controls]}")
    wrong_w = [(n["x"], n["w"]) for n in controls if n["w"] != FIELD_W]
    assert not wrong_w, (
        f"these controls are not {FIELD_W} wide: {wrong_w} - a form with two control widths in one column "
        f"reads as two forms; frame {shot}")
    wrong_edge = [(n["x"] + n["w"]) for n in controls if n["x"] + n["w"] != RIGHT]
    assert not wrong_edge, (
        f"these controls end at {wrong_edge}, not on the column's right edge {RIGHT}; frame {shot}")

    save = next((n for n in nodes if n["label"] == L["ar"]["save"] and n["w"] > 40), None)
    test = next((n for n in nodes if n["label"] == L["ar"]["test"]), None)
    assert save and test, f"no Save/Test key buttons; labels were {[n['label'] for n in nodes if n['label']][:20]}"
    assert save["x"] + save["w"] == RIGHT, (
        f"Save ends at {save['x'] + save['w']}, not on the fields' right edge {RIGHT}; frame {shot}")
    gap = save["x"] - (test["x"] + test["w"])
    # a pixel of slack: layout runs in logical pixels and the rounded corner of a pill lands on a half
    # pixel, which is why the Arabic row reads 11 where the English one reads 12 for the same spacing
    assert abs(gap - BTN_GAP) <= 1, (
        f"Save and Test key are {gap}px apart, not {BTN_GAP}: below about ten they read as one control; "
        f"frame {shot}")
    print(f"\nArabic settings: {len(controls)} controls at {FIELD_W} ending {RIGHT}; Save {save['x']}.."
          f"{save['x'] + save['w']}, Test key {test['x']}..{test['x'] + test['w']}, gap {gap}; frame {shot}")


def test_the_english_settings_form_mirrors_it(app_factory):
    a, nodes = _measure(app_factory, "en")
    shot = a.shot("/downloads/settings_en_1440.png",
                  proves="every control in the English settings form is 420 wide starting at 340, and Save "
                         "and Test key are 12px apart")

    controls = _form_controls(nodes)
    assert len(controls) >= 6, f"only {len(controls)} controls found in the form"
    wrong = [(n["x"], n["w"]) for n in controls if n["w"] != FIELD_W or n["x"] != LEFT]
    assert not wrong, (
        f"these controls are not {FIELD_W} wide starting at the column's left edge {LEFT}: {wrong}; "
        f"frame {shot}")

    save = next((n for n in nodes if n["label"] == L["en"]["save"] and n["w"] > 40), None)
    test = next((n for n in nodes if n["label"] == L["en"]["test"]), None)
    assert save and test, "no Save/Test key buttons"
    assert save["x"] == LEFT, f"Save starts at {save['x']}, not at the column's edge {LEFT}; frame {shot}"
    gap = test["x"] - (save["x"] + save["w"])
    assert abs(gap - BTN_GAP) <= 1, (
        f"Save and Test key are {gap}px apart, not {BTN_GAP}; frame {shot}")
    print(f"\nEnglish settings: {len(controls)} controls at {FIELD_W} from {LEFT}; Save {save['x']}.."
          f"{save['x'] + save['w']}, Test key {test['x']}..{test['x'] + test['w']}, gap {gap}; frame {shot}")
