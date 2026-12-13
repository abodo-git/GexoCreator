"""The edit screen's button row may not be painted off the edge of the screen.

Measured 2026-12-13 at 360 on the real app (frames /downloads/look4_en_edit_360.png and
/downloads/look4_ar_edit_360.png): the row holds Re-render, Save and Add scene. In English the Re-render pill
sits at x=24 with the page's padding and ends at 151. In Arabic the same pill is the leading control, and its
painted fill runs from x=248 to the last column of a 360-wide window - the rounded cap and its icon are cut
off by the edge. The semantics box reported 245..336, inside the content box, so a check that trusted the
layout tree passed while the screen showed a clipped button; the frame is what settles it, so this test reads
the frame.

The rule: the page keeps 24px of padding, so nothing may be painted in the last columns of the row's own band.
"""
import json
import os

import pytest

from .harness import seed_project

EDIT = {"en": "Edit scenes", "ar": "تعديل المشاهد"}
RERENDER = {"en": "Re-render", "ar": "إعادة التصيير"}


def _seed(home):
    return [seed_project(home, title="Healthy pack", with_video=True)]


def _edge_ink(path, y0, y1, cols=3):
    """Whether anything is painted in the last `cols` columns between y0 and y1."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    px = im.load()
    w, h = im.size
    bg = px[4, 4]
    hits = []
    for y in range(max(0, y0), min(h, y1)):
        for x in range(w - cols, w):
            p = px[x, y]
            if max(abs(p[i] - bg[i]) for i in range(3)) > 24:
                hits.append((x, y, p))
    return hits


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_the_edit_rows_buttons_stay_inside_the_page(app_factory, lang):
    page = app_factory(seed=_seed, lang=lang, size={"width": 360, "height": 800})
    page.click_label("Healthy pack")
    page.click_label(EDIT[lang])
    btn = [n for n in page.nodes() if n["label"] == RERENDER[lang] and n["h"] > 20]
    assert btn, f"no Re-render control on the edit screen: {page.texts()[:400]}"
    y0, y1 = btn[0]["y"] + 4, btn[0]["y"] + btn[0]["h"] - 4
    frame = page.shot(f"/downloads/edit_row_{lang}_360.png",
                      proves="the edit screen's button row at 360, nothing painted on the window edge")
    hits = _edge_ink(frame, y0, y1)
    assert not hits, (f"the button row is painted off the edge of the screen in {lang}: "
                      f"{len(hits)} pixels in the last 3 columns at y={y0}..{y1} - {hits[:4]}")
