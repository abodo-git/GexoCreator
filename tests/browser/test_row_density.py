"""One project row is one size, whatever the title's length.

The projects row is a bare Material ListTile, and ListTile changes its own layout when a title wraps: a
one-line title gets the two-line density, a wrapped title the three-line one. Measured at 430x900 in Arabic,
the subtitle sat 18 px below a one-line title and 26 px below a wrapped one, and the row grew from 64 to
108 px, so a list of projects read as rows of two different sizes.

A list is scanned, so the row keeps one size: the title is capped to a single line with an ellipsis and the
whole title stays one tap away on the detail screen. This holds that with the numbers the layout owns - the
row's height and the title-to-subtitle pitch, the same for a short title and for one long enough to
overflow - rather than with a constant somebody picked.
"""
import glob
import io
import json

import pytest
from PIL import Image

from .harness import seed_project

SHORT = "نصائح النوم"
LONG = "دليل شامل لتحسين جودة النوم العميق في الليالي الحارة وكيف تتجنب الاستيقاظ المتكرر"
INK = 450            # a glyph pixel: sum of R,G,B above this, so antialias fringes are not bands


def bands(im, x0=24, x1=356, y0=88, y1=300):
    """The text bands in the row's text column: (top, bottom) for each line of ink."""
    px = im.load()
    out = []
    for y in range(y0, y1):
        if any(sum(px[x, y][:3]) > INK for x in range(x0, x1)):
            if out and y - out[-1][1] <= 1:
                out[-1] = (out[-1][0], y)
            else:
                out.append((y, y))
    return [b for b in out if b[1] - b[0] >= 3]


def measure(a):
    """(bands, title-to-subtitle pitch, row height) for the one project on the screen."""
    im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
    b = bands(im)
    assert b, "no text ink found in the row"
    group = next(n for n in a.nodes() if n["role"] == "group")
    # the row's menu button is the one named control inside the row; found by name rather than by a size
    # constant, so widening it to a 48px thumb target does not break the measurement it feeds
    menu = next(n for n in a.nodes() if n["role"] == "button" and n["label"].strip() == "المزيد")
    height = 2 * (menu["y"] + menu["h"] // 2 - group["y"])
    pitch = b[1][0] - b[0][0] if len(b) > 1 else None
    return b, pitch, height


def retitle(path, title):
    """The same project, same screen, longer title: the app reads the project file on every render."""
    data = json.load(open(path, encoding="utf-8"))
    data["title"] = title
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)


def test_the_row_is_one_size_for_a_short_title_and_a_long_one(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=SHORT), lang="ar",
                    size={"width": 430, "height": 900})
    a.page.wait_for_timeout(2200)
    projects = sorted(glob.glob(f"{a.home}/projects/*.json"))
    assert len(projects) == 1, f"expected one seeded project, found {projects}"
    short, short_pitch, short_h = measure(a)
    a.shot("/downloads/row_density_short_430x900.png",
           proves="a one-line title sits in a row of this height, with this pitch to its subtitle")
    retitle(projects[0], LONG)
    a.click_label("الإعدادات")
    a.page.wait_for_timeout(900)
    a.click_label("المشاريع")
    a.page.wait_for_timeout(1600)
    long, long_pitch, long_h = measure(a)
    a.shot("/downloads/row_density_long_430x900.png",
           proves="a title long enough to overflow keeps the same row height and the same pitch")
    assert len(short) == 2, f"expected a title line and a subtitle line, measured {len(short)} bands"
    assert len(long) == 2, (f"the long title rendered {len(long) - 1} title lines; it must be capped to one "
                            f"so the row stays out of ListTile's three-line layout")
    assert long_h == pytest.approx(short_h, abs=1), (
        f"row height {long_h} for the long title against {short_h} for the short one")
    assert long_pitch == pytest.approx(short_pitch, abs=1), (
        f"title-to-subtitle pitch {long_pitch} for the long title against {short_pitch} for the short one")
