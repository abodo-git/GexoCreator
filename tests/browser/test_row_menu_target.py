"""The row's overflow button is a thumb target, and it must answer to a name.

At 360 the button's own box measured 40x40 and stopped short of the row's padding edge, so a press near
the trailing edge opened the project instead of the menu - a near miss landing on a different action. And
because a ListTile merges its children into one node, the button had no name of its own: a screen reader
read the row as "More, Healthy pack, Video ready", and a label-based tap hit the row.

So three claims, measured in both languages: the button is at least 48x48, a press at the row's trailing
edge opens the menu and does not open the project, and the button answers to the row's own word for it.
"""
import os

import pytest

from .harness import seed_project

WORDS = {
    "en": {"more": "More", "row": "Healthy pack", "item": "Open folder", "detail": "Edit scenes"},
    "ar": {"more": "المزيد", "row": "Healthy pack", "item": "فتح المجلد", "detail": "تعديل المشاهد"},
}


def _seed(home):
    return [seed_project(home, title="Healthy pack", with_video=True),
            seed_project(home, title="Second pack", with_video=False)]


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_the_row_menu_button_is_a_48px_named_target(app_factory, lang):
    wd = WORDS[lang]
    a = app_factory(seed=_seed, lang=lang, size={"width": 360, "height": 800})
    assert a.wait_for_text(wd["row"], timeout=15), f"the list never showed {wd['row']!r}: {a.texts()[:400]}"
    row = next((n for n in a.nodes() if wd["row"] in n["label"]), None)
    assert row, f"no row for {wd['row']!r}; the screen says: {a.texts()[:400]}"

    # 1. the button has a name of its own, so a screen reader can find it and a test can click it
    named = [n for n in a.nodes("button") if n["label"].strip() == wd["more"]]
    assert named, (f"the row's menu button has no name of its own, so it is unreachable by name; buttons were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in a.nodes('button')][:8]}")
    b = named[0]

    # 2. it is at least the minimum touch target in both directions
    assert b["w"] >= 48 and b["h"] >= 48, (
        f"the menu button measures {b['w']}x{b['h']}, under the 48px minimum, so a thumb misses it")

    # 3. and it reaches the row's trailing edge: a press there opens the menu, not the project
    shot = a.shot(f"/downloads/row_menu_target_{lang}_360.png",
                  proves=f"the row menu button's box against the row's trailing edge, at 360 in {lang}")
    edge = row["x"] + row["w"] - 2 if lang == "en" else row["x"] + 2
    a.page.mouse.click(edge, row["y"] + row["h"] // 2)
    # the menu's item is the thing asserted below, so the wait is that item appearing
    a.wait_for_text(wd["item"], timeout=15)
    texts = a.texts()
    assert wd["detail"] not in texts, (
        f"a press at the row's trailing edge opened the project instead of the menu: {texts[:400]}; frame {shot}")
    assert wd["item"] in texts, (
        f"a press at the row's trailing edge ({edge}px) opened nothing; the button's box is {b}, the row {row}: "
        f"{texts[:400]}; frame {shot}")
    a.page.keyboard.press("Escape")
    a.wait_for_text_gone(wd["item"], timeout=10)


BROKEN = {"en": {"delete": "Delete", "needle": "half-written"},
          "ar": {"delete": "حذف", "needle": "half-written"}}


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_the_unreadable_row_delete_button_is_a_48px_named_target(app_factory, lang):
    """The same two faults, on the row whose only action is destructive.

    The unreadable-project row is the other ListTile with a trailing button. Its tooltip merged into the row
    (which read "Delete, Unreadable project, half-written.json") and the button itself was an unnamed 40x40
    box. Here the near miss opens nothing, because the row has no on_click, but the control that deletes a
    file is the last place to leave unnamed and undersized.
    """
    wd = BROKEN[lang]

    def seed(home):
        seed_project(home, title="A project that loads", with_video=True)
        path = os.path.join(home, "projects", "half-written.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"id": "half-written", "title": "A save that stopped')
        return []

    a = app_factory(seed=seed, lang=lang, size={"width": 360, "height": 800})
    a.page.wait_for_timeout(1600)
    row = next((n for n in a.nodes() if wd["needle"] in n["label"] and n["w"] > 0 and n["h"] > 0), None)
    assert row, f"no unreadable row on screen; the screen says: {a.texts()[:400]}"

    named = [n for n in a.nodes("button") if n["label"].strip() == wd["delete"]]
    assert named, (f"the delete button on the unreadable row has no name of its own; buttons were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in a.nodes('button')][:8]}")
    b = named[0]
    assert b["w"] >= 48 and b["h"] >= 48, (
        f"the delete button measures {b['w']}x{b['h']}, under the 48px minimum, on a destructive action")
    # and it reaches the row's trailing edge, so the strip beside it does not belong to another action
    edge = abs((b["x"] + b["w"]) - (row["x"] + row["w"])) if lang == "en" else abs(b["x"] - row["x"])
    assert edge <= 1, (f"the delete button stops {edge}px short of the row's trailing edge: button {b}, row {row}")
    a.shot(f"/downloads/unreadable_row_{lang}_360.png",
           proves=f"the unreadable-project row with its delete button at 360 in {lang}")
