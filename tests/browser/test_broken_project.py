"""A project file that will not load: the app has to say so and offer to remove it, on a phone too.

Nothing had ever rendered this row. A damaged file is a real state - a half-written save, a copy cut
short, a disk that filled - and the row is the only way out of it, because the project it belongs to
cannot be opened. The app names project files from their titles, so a long title means a long file name,
and the row has to survive that on a 360px phone without turning into a paragraph.
"""
import os

import pytest

from .harness import seed_project

LONG = "a-save-that-stopped-half-way-through-writing-its-scenes.json"
SHORT = "half-written.json"


def _damage(home: str, name: str) -> str:
    path = os.path.join(home, "projects", name)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"id": "half-written", "title": "A save that stopped')
    return path


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (360, 800, "en"), (1440, 900, "en")])
def test_a_damaged_project_file_is_named_and_removable(app_factory, w, h, lang):
    def seed(home):
        seed_project(home, title="A project that loads")
        _damage(home, SHORT)
        _damage(home, LONG)

    a = app_factory(seed=seed, lang=lang, size={"width": w, "height": h})
    a.page.wait_for_timeout(1500)
    shot = a.shot(f"/downloads/broken_project_{lang}{w}.png",
                  proves=f"the unreadable-project rows on the Projects tab at {w} in {lang}")
    texts = a.texts()
    line = "مشروع غير مقروء" if lang == "ar" else "Unreadable project"
    assert texts.count(line) >= 2, f"a damaged project file is not reported: {texts[:400]}; frame {shot}"
    ns = a.nodes()

    def row(needle):
        """The tile whose accessible name carries this file name; the tile is title and subtitle together."""
        found = sorted((n for n in ns if needle in n["label"] and n["w"] > 0 and n["h"] > 0),
                       key=lambda n: n["w"] * n["h"])
        assert found, (f"no row carrying {needle!r}; nodes were "
                       f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
        return found[0]

    short_box, long_box = row(SHORT), row("a-save-that-stoppe")
    for box in (short_box, long_box):
        assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
            f"an unreadable-project row runs past the {w}px viewport: {box}; frame {shot}")
        if w == 1440:
            assert box["x"] >= 340 and box["x"] + box["w"] <= 1100, (
                f"an unreadable-project row is outside the 760 column at 1440: {box}; frame {shot}")
    # one extra line is expected and allowed: the hint has its own line, and the longest name still takes two
    # lines for itself (measured 80px for a short name, 100px for the 52-character one, at 360 in both
    # languages). What is not allowed is the row growing line by line with the title's length, which is what
    # happened before the name was shortened.
    assert long_box["h"] <= short_box["h"] + 24, (
        f"a 52-character file name made its row {long_box['h']}px tall against {short_box['h']}px for a short "
        f"name: the name wraps instead of being shortened and the row grows with the title's length; "
        f"frame {shot}")
    # a taller row must not push the list out of the screen: both damaged files stay visible at 360
    for box in (short_box, long_box):
        assert box["y"] + box["h"] <= h, (
            f"a damaged-project row sits below the bottom of the {h}px screen: {box}; frame {shot}")
    assert "\u2026" in texts, f"the long file name is shown whole instead of shortened: {texts[:400]}; frame {shot}"

    # the row's second line is the sentence that says what to do about it, and at 360px a 22-character
    # Arabic sentence beside a 30-character file name is the line most likely to be clipped or to turn the
    # row into a paragraph. It is part of the tile's accessible name, so it is asserted there.
    hint = {"ar": 'الملف تالف، يمكنك حذفه', "en": 'the file is damaged, delete it'}[lang]
    assert hint in texts, (
        f"the row names the file but never says what to do about it: {texts[:400]}; frame {shot}")
    assert hint in short_box["label"], (
        f"the hint is on screen but not part of the row it belongs to, so a screen reader reads the file "
        f"name alone: {short_box['label']!r}; frame {shot}")
    assert short_box["h"] <= 88, (
        f"the file name plus its hint made the row {short_box['h']}px tall at {w}px, which is more than "
        f"two lines of subtitle: the hint is wrapping into a paragraph; frame {shot}")
