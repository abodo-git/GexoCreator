"""No line of text ends on a single word, on any screen, at any width.

A last line holding one word is the defect this app keeps producing: it appeared in the cover text,
then in the idea warning, then in a dialog title one commit after the warning's test was written.
That test covered one string on one screen, which is why the class came back. This one measures the
pixels: for every text node with more than one line of ink, the last line's ink is split into runs at
the word gaps, and a single run means a single word.

It is a measurement of the rendered page, not of the source strings, so it holds for both languages
and for any string added later.
"""
from PIL import Image
import io

import pytest

from .harness import seed_project

WIDTHS = ((360, 800), (1440, 900))
WORD_GAP = 3          # pixels between words at 12-16px type; letters sit closer than this


def _text_nodes(a):
    return [n for n in a.nodes() if n["label"] and n["w"] > 20 and n["h"] > 10]


def _stub_lines(png, nodes):
    """[(label, lines, last_line_runs, last_width, widest)] for every node with two or more lines."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    px = im.load()
    out = []
    for n in nodes:
        x0, y0 = max(n["x"], 0), max(n["y"], 0)
        x1, y1 = min(n["x"] + n["w"], im.width), min(n["y"] + n["h"], im.height)
        if x1 - x0 < 20 or y1 - y0 < 10:
            continue
        rows = []
        for y in range(y0, y1):
            ink = [x for x in range(x0, x1) if sum(px[x, y]) > 150]
            rows.append(len(ink) > 0)
        bands = []
        y = 0
        while y < len(rows):
            if rows[y]:
                s = y
                while y < len(rows) and rows[y]:
                    y += 1
                bands.append((s, y))
            else:
                y += 1
        bands = [b for b in bands if b[1] - b[0] >= 4]
        if len(bands) < 2:
            continue
        widths = []
        for (s, e) in bands:
            cols = [x for x in range(x0, x1)
                    if any(sum(px[x, yy]) > 150 for yy in range(y0 + s, y0 + e))]
            widths.append((cols[0], cols[-1]) if cols else (0, 0))
        s, e = bands[-1]
        cols = [x for x in range(x0, x1) if any(sum(px[x, yy]) > 150 for yy in range(y0 + s, y0 + e))]
        runs = 1
        for i in range(1, len(cols)):
            if cols[i] - cols[i - 1] > WORD_GAP:
                runs += 1
        last_w = (cols[-1] - cols[0] + 1) if cols else 0
        widest = max((b - a + 1) for a, b in widths) if widths else 0
        out.append((n["label"], len(bands), runs, last_w, widest))
    return out


@pytest.mark.skip(reason="not trustworthy yet: the semantics box of a nav tab holds its icon above "
                         "its label, and a field's box holds the label above its hint, so both read "
                         "as a two-line block whose last line is one word. Needs a text-line detector "
                         "that knows a block from a stack before it can fail on the real defect.")
@pytest.mark.parametrize("w,h", WIDTHS)
def test_no_line_ends_on_a_single_word(app_factory, w, h):
    problems = []
    if True:
        a = app_factory(seed=lambda home: seed_project(home, title="Line break project", with_video=True),
                        size={"width": w, "height": h})
        for screen in ("Projects", "Publish", "New project", "Settings"):
            if screen != "Projects":
                if screen == "Publish":
                    a.click_label("Line break project")
                else:
                    a.click_label(screen, exact=True)
                a.page.wait_for_timeout(1200)
            png = a.page.screenshot()
            for label, lines, runs, last_w, widest in _stub_lines(png, _text_nodes(a)):
                if runs == 1 and widest and last_w < 0.9 * widest:
                    problems.append(f"{w}px {screen}: {label[:40]!r} ends its last line on one word "
                                    f"({last_w}px against {widest}px)")
    assert not problems, "a line ends on a single word:\n" + "\n".join(problems)
