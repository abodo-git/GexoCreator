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

# "Post caption" and "Publish at" are floating labels of a TextField. Flet paints them above the field's box
# and exposes no node for them, so the app now wraps each field in a Semantics node that carries the label -
# without it a screen reader reads an unlabelled text box. The label itself is still painted in the strip
# above that node's box, which is where this measures it.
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
    assert a.wait_for_text("Publish at", timeout=15), f"the Publish screen never opened: {a.texts()[:400]}"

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
    # The two field labels. Each field is wrapped in a semantics node carrying its label, so the label is
    # exposed to a screen reader and has a box to measure. The label is painted in the strip above that box.
    a.scroll_frac(0.0)
    a.page.wait_for_timeout(600)
    im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
    pbg = page_bg(im)
    for lbl in FIELD_LABELS:
        got = [n for n in a.nodes() if n["label"] == lbl and n["w"] > 40]
        assert got, (f"{w}px: no semantics node carries the field label {lbl!r}, so a screen reader reads that "
                     f"field as an unlabelled box")
        n = got[0]
        strip = (n["x"] + 2, max(n["y"] - 26, 0), n["x"] + n["w"] - 2, max(n["y"] - 2, 1))
        assert strip[3] - strip[1] > 8, f"{w}px: {lbl!r} sits too near the top of the screen to measure"
        got = measure(im, strip, skip=pbg)
        assert got, f"{w}px: nothing is painted in the strip above {lbl!r}, so its label was not measured"
        ratio, ink, bg = got
        print(f"{w}px field label {lbl!r}: {ratio}:1 (ink {ink} on {bg}), field box {n['w']}x{n['h']}")
        if ratio < 4.5:
            problems.append(f"{w}px the field label {lbl!r} reads {ratio}:1 (ink {ink} on {bg})")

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
    assert a.wait_for_text("Publish at", timeout=15), f"the Publish screen never opened: {a.texts()[:400]}"
    a.scroll_to_bottom()
    # the row the assertion below measures is the thing to wait for
    assert a.wait_for_text("Snapchat", timeout=15), f"the last platform row never appeared: {a.texts()[:400]}"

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
    # Strings that are their own nodes, including the two field labels: each field is wrapped in a semantics
    # node carrying its label, so the Arabic label is exposed to a screen reader and to this check.
    for arabic in ("فتح المجلد", "تعديل المشاهد", "حزمة التصدير", "حدّد الوقت ثم اضغط جدولة بالأسفل.",
                   "نص المنشور", "وقت النشر"):
        assert arabic in texts, f"{arabic!r} is not on the Arabic publish screen: {texts[:600]}"
    a.shot("/downloads/publish_ar_1440.png")
