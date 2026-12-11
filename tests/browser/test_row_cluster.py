"""The platform row's three actions are one cluster at the row's trailing edge.

Read off the frame at 1440, the three buttons looked spread across the row: a right-aligned platform name
and a left-aligned cluster in the same row leaves a wide gap in the middle, and the eye reads that gap as
the buttons being spread. Measured, they were already one cluster - in Arabic the filled button sits at
the column's left edge 340..457, Schedule next to it at 467..553, Export pack after that at 564..662, so
the gaps are 10 and 11.

Those numbers were the Row's default spacing, which is not a decision anybody made. This pins the cluster
to BTN_GAP and holds it in both languages, because the one thing that would make the row read as three
unrelated buttons is the gaps drifting apart in a later change.
"""
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

W, H = 1440, 900
LEFT, COL = 340, 760
RIGHT = LEFT + COL
BTN_GAP = 12           # gexocreator/ui/app.py: BTN_GAP

# The row is found by its name in the language under test. It was found by the English "Telegram" in both,
# and on 2026-12-11 that went red the moment the Arabic screen started naming the platforms in Arabic: the
# Arabic row is "قناة تيليجرام" and the search saw no Telegram row at all. The name is not what this file
# checks - the three buttons' geometry is - so each language gets its own, and a missing row still fails.
L = {
    "ar": {"open": "Words project", "row": "تيليجرام", "trail": ["ربط الحساب", "جدولة", "حزمة التصدير"]},
    "en": {"open": "Words project", "row": "Telegram", "trail": ["Link account", "Schedule", "Export pack"]},
}


def _cluster(app_factory, lang):
    """The Telegram row's buttons in the language under test, left to right, with the row's own box."""
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang=lang, size={"width": W, "height": H})
    a.page.wait_for_timeout(1500)
    a.click_label(L[lang]["open"])
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the platform row was read"
    tile = next((n for n in nodes if n["label"] and L[lang]["row"] in n["label"]), None)
    assert tile, (f"no {L[lang]['row']!r} row on the {lang} screen; labels were "
                  f"{[n['label'] for n in nodes if n['label']][:20]}")
    btns = [n for n in nodes if n["label"] in L[lang]["trail"]
            and tile["y"] - 2 <= n["y"] <= tile["y"] + tile["h"] + 2]
    return a, tile, sorted(btns, key=lambda n: n["x"])


def test_the_arabic_row_buttons_are_one_cluster_at_the_left_edge(app_factory):
    a, tile, btns = _cluster(app_factory, "ar")
    shot = a.shot("/downloads/row_cluster_ar_1440.png",
                  proves="the Arabic row's three buttons are one cluster at the column's left edge, 12px apart")
    assert len(btns) == 3, f"expected three buttons in the row, saw {[(n['label'], n['x']) for n in btns]}"
    gaps = [btns[i + 1]["x"] - (btns[i]["x"] + btns[i]["w"]) for i in range(2)]
    # a pixel of slack per gap: layout runs in logical pixels, and a rounded pill lands on a half pixel
    assert all(abs(g - BTN_GAP) <= 1 for g in gaps), (
        f"the Arabic row's button gaps are {gaps}, not {BTN_GAP} each: three actions that belong to "
        f"one row have to read as one cluster; buttons at "
        f"{[(n['label'], n['x'], n['w']) for n in btns]}; frame {shot}")
    assert btns[0]["x"] == LEFT, (
        f"the cluster starts at x={btns[0]['x']}, not at the column's left edge {LEFT} - in right-to-left "
        f"flow the trailing edge of the row is its left one; frame {shot}")
    assert len({n["y"] for n in btns}) == 1, f"the buttons are not on one line: {[(n['label'], n['y']) for n in btns]}"
    print(f"\nArabic row: {[(n['label'], n['x'], n['x'] + n['w']) for n in btns]}, gaps {gaps}; frame {shot}")


def test_the_english_row_buttons_are_one_cluster_at_the_right_edge(app_factory):
    a, tile, btns = _cluster(app_factory, "en")
    shot = a.shot("/downloads/row_cluster_en_1440.png",
                  proves="the English row's three buttons are one cluster at the column's right edge, 12px apart")
    assert len(btns) == 3, f"expected three buttons in the row, saw {[(n['label'], n['x']) for n in btns]}"
    gaps = [btns[i + 1]["x"] - (btns[i]["x"] + btns[i]["w"]) for i in range(2)]
    assert all(abs(g - BTN_GAP) <= 1 for g in gaps), (
        f"the English row's button gaps are {gaps}, not {BTN_GAP} each; buttons at "
        f"{[(n['label'], n['x'], n['w']) for n in btns]}; frame {shot}")
    last = btns[-1]
    assert last["x"] + last["w"] == RIGHT, (
        f"the cluster ends at x={last['x'] + last['w']}, not on the column's right edge {RIGHT}; frame {shot}")
    assert len({n["y"] for n in btns}) == 1, f"the buttons are not on one line: {[(n['label'], n['y']) for n in btns]}"
    print(f"\nEnglish row: {[(n['label'], n['x'], n['x'] + n['w']) for n in btns]}, gaps {gaps}; frame {shot}")
