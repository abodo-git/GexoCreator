"""Where the controls and the two field texts sit, measured from the rendered screen.

Three defects came out of one reading of the publish screen:

* The filled control on every platform row was "Export pack", the fallback, while "Link account" - the one
  action that makes scheduling possible on that platform - was plain text beside it.
* The caption field followed the caption's own script instead of the interface's, so in the Arabic screen a
  Latin caption hugged the far left of the box while its label sat at the right edge.
* The "Publish at" field had its label at the right and its value at the left in Arabic: two edges in one
  field.

Each is measured here from pixels: which edge each field's text starts from, against the edge its own label
starts from. The label edge is read from the strip above the field's
semantics box, where Flet paints the floating label.
"""
import io

import pytest
from PIL import Image

from gexocreator.publish.platforms import PLATFORMS

from .harness import seed_project
from .test_publish_fold import _lum, page_bg

def _dominant(im, box):
    """The colour a control's own box is mostly painted with: its fill, or the page behind a text button."""
    x0, y0, x1, y1 = [int(v) for v in box]
    px = im.load()
    counts = {}
    for x in range(max(x0, 0), min(x1, im.width)):
        for y in range(max(y0, 0), min(y1, im.height)):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    return max(counts, key=counts.get) if counts else None


def _filled(im, n, pbg):
    """(is it painted with a fill, the box's dominant colour, the pixel at its centre)."""
    box = (n["x"] + 5, n["y"] + 5, n["x"] + n["w"] - 5, n["y"] + n["h"] - 5)
    dom = _dominant(im, box)
    if dom is None:
        return None, None, None
    cx, cy = n["x"] + n["w"] // 2, n["y"] + n["h"] // 2
    centre = im.load()[cx, cy][:3] if 0 <= cx < im.width and 0 <= cy < im.height else None
    return abs(_lum(dom) - _lum(pbg)) > 0.02, dom, centre


def _content_band(a, height: int):
    """The part of the window the scrolling content is actually painted in.

    The header is fixed above it and the bottom nav is painted over it, so a row's semantics box can sit
    inside the window while the pixels at those coordinates belong to the header or the nav.
    """
    rects = a.page.evaluate("""() => { const out = [];
        document.querySelectorAll('flt-semantics').forEach(e => {
            const s = getComputedStyle(e);
            if (s.overflowY === 'scroll' || s.overflowY === 'auto') {
                const r = e.getBoundingClientRect();
                out.push({top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height)}); } });
        return out; }""")
    tall = [r for r in rects if r["h"] > 100]
    if not tall:
        return (0, height)
    best = max(tall, key=lambda r: r["h"])
    return (max(best["top"], 0), min(best["bottom"], height))


def _rows(buttons):
    """Group a row's buttons: they share a band of the page. Rows are 70px apart at 1440 and about 135px at
    360, and a phone row's optional line sits about 36px above its main line, so a 50px gap splits rows."""
    rows, cur = [], []
    for b in sorted(buttons, key=lambda n: (n["y"], n["x"])):
        if cur and b["y"] - cur[-1]["y"] > 50:
            rows.append(cur)
            cur = []
        cur.append(b)
    if cur:
        rows.append(cur)
    return rows


def _ink_span(im, box, bg):
    """First and last column holding ink inside a box, or None."""
    x0, y0, x1, y1 = [int(v) for v in box]
    px = im.load()
    cols = []
    for x in range(max(x0, 0), min(x1, im.width)):
        for y in range(max(y0, 0), min(y1, im.height)):
            if abs(_lum(px[x, y][:3]) - _lum(bg)) > 0.05:
                cols.append(x)
                break
    return (min(cols), max(cols)) if cols else None


def _settled_frame(a, tries: int = 8, gap: int = 400):
    """The frame the app has stopped changing.

    A screenshot taken while Flutter is still painting the first frame of a screen returns the previous
    screen, and every number below would then describe the wrong page. Two identical frames in a row mean
    the canvas has settled; this cost a flaky run before it was added.
    """
    last = a.page.screenshot()
    for _ in range(tries):
        a.page.wait_for_timeout(gap)
        cur = a.page.screenshot()
        if cur == last:
            return Image.open(io.BytesIO(cur)).convert("RGB")
        last = cur
    return Image.open(io.BytesIO(last)).convert("RGB")


ROW_BUTTONS = ("Export pack", "Link account", "Schedule", "Direct publish")
PLATFORM_NAMES = tuple(p.name for p in PLATFORMS.values())


def _settled_frame_and_nodes(a, tries: int = 8, gap: int = 400):
    """A frame the canvas has stopped changing, and the node tree that belongs to it.

    Read the other way round - nodes first, then a frame - the two disagree by whatever the page was still
    moving when the nodes were read, which is how a row at y=562 got measured against pixels that had already
    slid to y=600. So: settle the frames, then read the nodes, then confirm the canvas has not moved since.
    """
    png = a.page.screenshot()
    for _ in range(tries):
        a.page.wait_for_timeout(gap)
        nxt = a.page.screenshot()
        if nxt == png:
            break
        png = nxt
    nodes = a.nodes()
    after = a.page.screenshot()
    moved = after != png
    return Image.open(io.BytesIO(after)).convert("RGB"), nodes, moved


def _row_platform(nodes, row):
    """Which platform a row belongs to: the name nearest above its buttons.

    A row's buttons are the same three controls on every platform, so the count of rows measured says nothing
    unless each one can be attributed; without this the check could measure one row nine times and report
    nine. The name is read directionally - a platform's name sits above its own controls, 81px above them on
    a phone row and on the same line on a wide one - because a plain nearest-node rule at 360px picks the next
    row's name, which is 54px away from the previous row's buttons.
    """
    top = min(b["y"] for b in row)
    best = None
    for n in nodes:
        for name in PLATFORM_NAMES:
            if n["label"].startswith(name):
                d = top - n["y"]
                if -12 <= d <= 120 and (best is None or d < best[1]):
                    best = (name, d)
    return best[0] if best else None


@pytest.mark.parametrize("w,h", [(1440, 900), (360, 800)])
def test_the_filled_control_on_a_row_is_its_primary_path(app_factory, w, h):
    """Which control on a row carries the fill, read from the frame and the node tree that belong together.

    The first version read one frame per scroll position, nodes first, and flipped between passing and
    reporting no fill at all on identical code. That was the node tree and the frame describing different
    moments; it is reported here as `moved` rather than retried away.

    The check skips rows that are not wholly inside the scrolling content's own band, because a row under the
    fixed header or under the bottom nav is not the pixels its box claims. A check that skips rows has to say
    how many it did not skip, and the number that means something here is not readings but platforms: every
    one of the app's own platform rows has to be measured, so a layout change that pushes rows out of the
    band goes red naming the rows it never saw instead of passing on the ones it caught.
    """
    a = app_factory(seed=lambda home: seed_project(home, title="Edges project", with_video=True),
                    size={"width": w, "height": h})
    a.click_label("Edges project")
    a.page.wait_for_timeout(1500)

    readings, seen_rows, moved, failures = 0, {}, [], []
    # Steps small enough that every row passes fully through the band at least once at either width: rows are
    # 70px apart at 1440 and about 135px at 360, and the band holds two to five of them.
    for f in (0.0, 0.12, 0.25, 0.37, 0.5, 0.62, 0.75, 0.87, 1.0):
        a.scroll_frac(f)
        im, nodes, shifted = _settled_frame_and_nodes(a)
        if shifted:
            moved.append(f"scroll {f}")
        pbg = page_bg(im)
        band = _content_band(a, im.height)
        buttons = [n for n in nodes if n["label"] in ROW_BUTTONS and n["w"] > 20 and n["h"] >= 10]
        for row in _rows(buttons):
            if not any(n["label"] == "Schedule" for n in row):
                continue                        # the top or bottom of a row, cut by the viewport
            if any(n["y"] < band[0] or n["y"] + n["h"] > band[1] or n["x"] + n["w"] > im.width
                   for n in row):
                # A row scrolled under the fixed header, or one the bottom nav is painted over: its box is
                # not the pixels under it. Measured as if it were, the nav's own surface colour (32,32,32) and
                # the page background under the header read as "no filled control" on rows that were never
                # visible. That was the whole flake - not paint lag and not a dropped semantics node.
                continue
            labels = [n["label"] for n in row]
            seen = [(n["label"],) + _filled(im, n, pbg) for n in row]
            filled = [t[0] for t in seen if t[1]]
            readings += 1
            plat = _row_platform(nodes, row)
            if plat is None:
                failures.append(f"scroll {f}: a row of buttons {labels} has no platform name within 80px, "
                                f"so it cannot be attributed to a platform")
            else:
                seen_rows[plat] = seen_rows.get(plat, 0) + 1
            if len(filled) != 1:
                failures.append(f"scroll {f}: {plat or 'an unattributed'} row has {len(filled)} filled "
                                f"controls {filled} among {labels}; colours {seen}; boxes "
                                f"{[(n['label'], n['x'], n['y'], n['w'], n['h']) for n in row]}")
            elif "Link account" in labels and filled[0] != "Link account":
                failures.append(f"scroll {f}: the {plat or 'unattributed'} row offers Link account but "
                                f"{filled[0]!r} is filled; colours {seen}")
            elif "Link account" not in labels and filled[0] != "Export pack":
                failures.append(f"scroll {f}: the {plat or 'unattributed'} manual-only row fills "
                                f"{filled[0]!r}; colours {seen}")
    print(f"{w}px: {readings} row readings over {len(seen_rows)} of {len(PLATFORM_NAMES)} platform rows; "
          f"the canvas moved while the nodes were read at {moved or 'no scroll'}")
    missing = [n for n in PLATFORM_NAMES if n not in seen_rows]
    assert not missing, (
        f"{w}px: {len(missing)} platform rows were never measured on screen, so this check is not checking "
        f"what it claims: {missing}. Rows it did measure: {sorted(seen_rows)}")
    assert not failures, ("the filled control is not the row's primary path, or the node tree and the frame "
                          "disagree:\n" + "\n".join(failures))


@pytest.mark.parametrize("lang,edge", [("en", "left"), ("ar", "right")])
def test_a_field_and_its_label_start_from_the_same_edge(app_factory, lang, edge):
    """Both fields, in the language whose edge they should share. The caption is deliberately Latin in the
    Arabic frame: that is the case the defect was found in, and the field has to follow the interface, not
    the caption."""
    title = "Edges project" if lang == "en" else "مشروع الحواف"
    labels = ["Post caption", "Publish at"] if lang == "en" else ["نص المنشور", "وقت النشر"]

    def seed(home):
        import json
        import os
        if lang == "ar":
            with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"ui_lang": "ar"}, f)
        return seed_project(home, title=title, with_video=True)

    a = app_factory(seed=seed, lang=lang, size={"width": 1440, "height": 900})
    a.click_label(title)
    a.page.wait_for_timeout(2000)
    a.scroll_frac(0.0)
    im = _settled_frame(a)
    pbg = page_bg(im)
    nodes = a.nodes()

    for lbl in labels:
        got = [n for n in nodes if n["label"] == lbl and n["w"] > 40]
        assert got, f"{lang}: no field carries the label {lbl!r}"
        n = got[0]
        x0, y0, x1, y1 = n["x"], n["y"], n["x"] + n["w"], n["y"] + n["h"]
        # inset the strip: an outlined field's rounded corner bulges a few pixels above its own top edge, and
        # that arc at the far right reads as a glyph 3px from the edge when the label really starts at 17px
        lab = _ink_span(im, (x0 + 10, max(y0 - 26, 0), x1 - 10, max(y0 - 6, 1)), pbg)
        val = _ink_span(im, (x0 + 6, y0 + 6, x1 - 6, y1 - 6), pbg)
        assert lab, f"{lang}: nothing painted above the {lbl!r} field to measure its label edge"
        assert val, f"{lang}: no text inside the {lbl!r} field"
        if edge == "right":
            lab_gap, val_gap = x1 - lab[1], x1 - val[1]
        else:
            lab_gap, val_gap = lab[0] - x0, val[0] - x0
        print(f"{lang} {lbl!r}: label ink {lab} starts {lab_gap}px from the {edge}; text ink {val} "
              f"{val_gap}px; field box {x0},{y0} {n['w']}x{n['h']}")
        assert val_gap < 60, (f"{lang}: the text in {lbl!r} starts {val_gap}px from the {edge} edge while the "
                              f"label starts {lab_gap}px from it, so the field follows the wrong direction")
        if lbl in ("Post caption", "نص المنشور"):
            assert abs(val_gap - lab_gap) <= 6, (
                f"{lang}: the {lbl!r} label starts {lab_gap}px from the {edge} and its text {val_gap}px, so the "
                f"field is using two edges")
        else:
            # The help line ("Set a time, then press Schedule below.") sits in the same band above this field,
            # so its ink joins the label's in any strip wide enough to hold the label. The label's exact edge
            # cannot be read here; the side it sits on can, and the old screen had the value on the other side.
            assert lab_gap < 40, (f"{lang}: the {lbl!r} label sits {lab_gap}px from the {edge} edge, not at it")
    a.shot(f"/downloads/publish_edges_{lang}.png")
