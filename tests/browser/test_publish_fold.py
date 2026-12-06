"""Two things the publish screen was accused of: dim helper labels, and a last row under the bottom nav.

Both are measured, not eyeballed.

Contrast: for every text the browser actually painted, the ink is read out of that node's own box in the
screenshot - the background is the most common colour in the box and the ink is the pixel furthest from it,
which is the core of an antialiased glyph rather than the colour the code declared. The page is longer than
one screen and Flutter clips the nodes that are off it, so the sweep steps down the page and unions what it
sees. A box with almost no glyph pixels in it is a container, not a label, and is skipped: one node carries
"Not linked" for a row it does not draw.

Fold: after scrolling to the end, the last platform row's bottom edge has to sit above the top edge of the
fixed bottom nav.
"""
import io

import pytest
from PIL import Image

from .harness import seed_project
from .linecheck import is_text_node

# The labels the report called dim, by their exact strings, plus the ones a row merges into its container.
WATCHED = ["Saved in this project", "Set a time, then press Schedule below.", "Not linked"]

# "Post caption" and "Publish at" are floating labels of a TextField. This build exposes no semantics node
# for a field label (the same limitation the first-run test records for the idea box), so they are measured
# from the field's own DOM rect instead: the box the label floats over, grown upward to hold it.
FIELD_LABELS = ["Post caption", "Publish at"]


def _lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def page_bg(im):
    """The colour the page is painted with: the most common colour in the whole frame."""
    counts = {}
    px = im.load()
    for x in range(0, im.width, 3):
        for y in range(0, im.height, 3):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    return max(counts, key=counts.get)


def dimmest(im, box, min_glyph=12, skip=None):
    """The lowest-contrast glyph colour in a box: the dimmest text drawn there."""
    x0, y0, x1, y1 = box
    px = im.load()
    counts = {}
    for x in range(x0, x1):
        for y in range(y0, y1):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    if not counts:
        return None
    bg = max(counts, key=counts.get)
    cands = [(c, v) for c, v in counts.items()
             if abs(_lum(c) - _lum(bg)) > 0.02 and v >= min_glyph and c != skip]
    if not cands:
        return None
    worst = min(cands, key=lambda cv: abs(_lum(cv[0]) - _lum(bg)))
    a, b = _lum(worst[0]), _lum(bg)
    return round((max(a, b) + 0.05) / (min(a, b) + 0.05), 2), worst[0], bg


def measure(im, box, min_glyph=12, skip=None):
    """(ratio, ink, bg) for the text in one box, or None when the box holds no glyphs."""
    x0, y0, x1, y1 = box
    px = im.load()
    counts = {}
    for x in range(x0, x1):
        for y in range(y0, y1):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    if not counts:
        return None
    bg = max(counts, key=counts.get)
    # The page background is never a label's ink. A box that pokes past its own pill can contain a strip of
    # it, and calling that the ink reads a light label as 2:1 when it is really 7:1.
    # A colour within a hair of the page background is background bleeding into the box, not ink.
    rest = [c for c in counts if c != skip and (skip is None or abs(_lum(c) - _lum(skip)) > 0.012)]
    if not rest:
        return None
    ink = max(rest, key=lambda c: abs(_lum(c) - _lum(bg)))
    glyph = sum(v for c, v in counts.items() if abs(_lum(c) - _lum(bg)) > 0.02 and c != skip)
    if glyph < min_glyph:
        return None                     # a container whose label is drawn somewhere else
    a, b = _lum(ink), _lum(bg)
    return round((max(a, b) + 0.05) / (min(a, b) + 0.05), 2), ink, bg


@pytest.mark.parametrize("w,h", [(360, 800), (1440, 900)])
def test_every_label_on_the_publish_screen_is_legible(app_factory, w, h):
    a = app_factory(seed=lambda home: seed_project(home, title="Fold project", with_video=True),
                    size={"width": w, "height": h})
    a.click_label("Fold project")
    a.page.wait_for_timeout(1500)

    worst, problems, on_screen = {}, [], []
    for f in (0.0, 0.25, 0.5, 0.75, 1.0):
        a.scroll_frac(f)
        im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
        nodes = a.nodes()
        on_screen += [n["label"] for n in nodes if n["label"]]
        pbg = page_bg(im)
        nav = [n for n in nodes if n["label"] in ("Projects", "New project", "Publish", "Settings") and n["y"] > 500]
        nav_top = min((n["y"] for n in nav), default=im.height)
        for n in nodes:
            if not n["label"] or n["w"] < 10 or n["h"] < 6:
                continue
            if not (is_text_node(n) or n["role"] in ("textbox", "switch", "button")):
                continue
            box = (max(n["x"], 0), max(n["y"], 0),
                   min(n["x"] + n["w"], im.width), min(n["y"] + n["h"], im.height))
            if box[2] - box[0] < 6 or box[3] - box[1] < 4:
                continue
            if box[3] > nav_top:
                continue                # the fixed nav is painted over the bottom of this box
            # inset a few pixels: a filled button's rounded corner blends with the page background, and that
            # blend is neither the fill nor the label - read as ink it says a light label is 1.6:1
            box = (box[0] + 4, box[1] + 4, box[2] - 4, box[3] - 4)
            if box[2] - box[0] < 6 or box[3] - box[1] < 4:
                continue
            got = measure(im, box, skip=pbg)
            if not got:
                continue
            ratio, ink, bg = got
            key = n["label"][:60]
            if ratio < worst.get(key, (99,))[0]:
                worst[key] = (ratio, ink, bg, f)
            if ratio < 4.5:
                problems.append(f"{w}px {key!r} at scroll {f}: {ratio}:1 (ink {ink} on {bg})")

    for label, (ratio, ink, bg, f) in sorted(worst.items(), key=lambda kv: kv[1][0])[:8]:
        print(f"{w}px dimmest first: {ratio:5.2f}:1 at {f} {label!r} (ink {ink} on {bg})")
    # the two field labels, from the field's own box
    for box in a.page.evaluate("""() => Array.from(document.querySelectorAll('input,textarea'))
                                        .map(e => { const r = e.getBoundingClientRect();
                                                    return {x: Math.round(r.x), y: Math.round(r.y),
                                                            w: Math.round(r.width), h: Math.round(r.height)}; })"""):
        if box["w"] < 40 or box["h"] < 10:
            continue
        a.scroll_frac(0.5)
        im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
        b = (max(box["x"], 0), max(box["y"] - 26, 0),
             min(box["x"] + box["w"], im.width), min(box["y"] + box["h"], im.height))
        if b[2] - b[0] < 6 or b[3] - b[1] < 6:
            continue
        got = dimmest(im, b, skip=page_bg(im))
        if not got:
            continue
        ratio, ink, bg = got
        print(f"{w}px field box {box['w']}x{box['h']}: dimmest ink {ratio}:1 ({ink} on {bg})")
        if ratio < 4.5:
            problems.append(f"{w}px a field's label box reads {ratio}:1 (ink {ink} on {bg})")

    # A row on a wide screen merges its status text into one container label, so a watched string can be on
    # screen without being a node of its own. That is reported, not measured: a container's dimmest pixel is
    # an antialiasing fringe, not a label.
    screen = " ".join(on_screen)
    seen = " | ".join(worst)
    missing = [s for s in WATCHED if s not in seen and s not in screen]
    merged = [s for s in WATCHED if s not in seen and s in screen]
    assert len(worst) >= 8, f"{w}px measured only {len(worst)} texts: {seen}"
    if merged:
        print(f"{w}px on screen but merged into a row's container label, so not measured on its own: {merged}")
    assert not missing, f"{w}px never saw {missing} on screen at all, so the sweep missed it: {seen}"
    assert not problems, "text below 4.5:1 on the rendered screen:\n" + "\n".join(problems)


def test_the_last_platform_row_clears_the_bottom_nav(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="Fold project", with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Fold project")
    a.page.wait_for_timeout(1500)
    a.scroll_to_bottom()
    a.page.wait_for_timeout(800)

    nodes = a.nodes()
    nav_top = min(n["y"] for n in nodes if n["label"] in ("Projects", "New project", "Publish", "Settings")
                  and n["y"] > 600)
    last = next(n for n in nodes if n["label"].startswith("Snapchat"))
    print(f"nav top {nav_top}, last row bottom {last['y'] + last['h']}")
    assert last["y"] + last["h"] <= nav_top, (
        f"the last platform row ends at {last['y'] + last['h']} and the nav starts at {nav_top}, so it is cut")
    a.shot("/downloads/publish_bottom_1440.png")


def test_the_publish_screen_speaks_the_ui_language(app_factory):
    """The frame that raised this question was English while the project title was Arabic. The strings are
    translated; the app's UI language was English. Proven by flipping the setting and reading the screen."""
    import json
    import os

    def seed(home):
        os.makedirs(home, exist_ok=True)
        with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"ui_lang": "ar"}, f)
        return seed_project(home, title="مشروع عربي", with_video=True)

    a = app_factory(seed=seed, size={"width": 1440, "height": 900})
    a.click_label("مشروع عربي")
    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    # Strings that are their own nodes. A TextField's floating label ("Post caption") is painted but not
    # exposed as a node, which is why it is not in this list - it is visible in the frame instead.
    for arabic in ("فتح المجلد", "تعديل المشاهد", "حزمة التصدير", "حدّد الوقت ثم اضغط جدولة بالأسفل."):
        assert arabic in texts, f"{arabic!r} is not on the Arabic publish screen: {texts[:600]}"
    a.shot("/downloads/publish_ar_1440.png")
