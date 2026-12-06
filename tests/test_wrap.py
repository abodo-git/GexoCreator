"""Line breaking: lines should be close to equal width, and a one-word last line is a failure.

Greedy filling put "Fewer tools, ship" on one line and "early" on the next, which splits a verb from its
adverb and leaves four letters alone on the last line - the sort of thing a viewer reads as machine-set.
These tests measure the ink of each line on the finished image, not the font's idea of a line, because the
font's boxes differ between Arabic and Latin and the ink is what a viewer sees."""
from __future__ import annotations
import numpy as np
import pytest
from PIL import Image

from gexocreator.core.project import Project, Scene
from gexocreator.video.cover import render_cover


def ink_lines(img, threshold=235, gap=3):
    """Widths of the ink bands in a picture, top to bottom: [(top, bottom, left, right, width)]."""
    a = np.asarray(img.convert("RGB")).astype(int)
    ink = a.min(axis=2) > threshold
    rows = ink.any(axis=1)
    bands, start = [], None
    for y, on in enumerate(rows):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if y - start >= 4:
                bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, len(rows) - 1))
    # merge bands that belong to one line: accents, dots and descenders. A fixed gap is not enough - the
    # dot under the Arabic jeem sits 10 rows below the line body while the gap between two lines is 47 -
    # so a band that is much shorter than the one above it and close to it is a dot, not a line.
    merged = []
    for b in bands:
        if merged:
            prev = merged[-1]
            ph, bh = prev[1] - prev[0] + 1, b[1] - b[0] + 1
            close = b[0] - prev[1] - 1
            if close <= gap or (bh <= 0.3 * ph and close <= int(0.2 * ph)):
                merged[-1] = (prev[0], b[1])
                continue
        merged.append(list(b))
    out = []
    for y0, y1 in merged:
        xs = np.where(ink[y0:y1 + 1].any(axis=0))[0]
        if len(xs) >= 2:
            out.append((y0, y1, int(xs.min()), int(xs.max()), int(xs.max() - xs.min() + 1)))
    return out


EN = ["Fewer tools, ship early", "The quiet power of shipping on Fridays", "How I stopped rewriting the same paragraph"]
AR = ["قلل الأدوات وانشر مبكرًا", "القوة الهادئة للنشر يوم الجمعة", "كيف توقفت عن إعادة كتابة الفقرة نفسها"]


@pytest.mark.parametrize("aspect", ["16:9", "9:16", "1:1", "4:5", "2:3"])
@pytest.mark.parametrize("lang,titles", [("en", EN), ("ar", AR)])
def test_no_cover_title_ends_with_a_widow(tmp_path, aspect, lang, titles):
    for title in titles:
        p = Project(lang=lang, aspect=aspect, title=title, scenes=[Scene(title=title, narration="x", style=0)])
        out = str(tmp_path / ("c_%s_%s.png" % (lang, aspect.replace(":", "x"))))
        render_cover(p, out)
        img = Image.open(out)
        lines = ink_lines(img)
        assert lines, f"no ink found for {title!r}"
        widths = [w for *_, w in lines]
        if len(widths) > 1:
            assert widths[-1] >= 0.5 * max(widths), (
                f"{lang} {aspect} {title!r} ends with a widow: line widths {widths} of {img.width} px")


def test_the_greedy_break_is_the_one_that_would_fail(tmp_path):
    """The old behaviour, reconstructed: filling each line as far as it goes leaves 'early' alone on the
    last line at 16:9. If this ever stops being true the test above has lost its teeth."""
    from gexocreator.video.render import SceneRenderer, ASPECTS
    W, H = ASPECTS["16:9"]
    r = SceneRenderer(W, H, "en")
    title = EN[0]
    max_w = int(W * 0.84)
    f = __import__("gexocreator.video.text", fromlist=["font"]).font(int(min(W, H) * 0.14), "bold", title)
    from gexocreator.video.text import shape
    words, cur, greedy = title.split(), [], []
    for w in words:
        trial = " ".join(cur + [w])
        if cur and f.getlength(shape(trial, False)) > max_w:
            greedy.append(" ".join(cur)); cur = [w]
        else:
            cur.append(w)
    greedy.append(" ".join(cur))
    gw = [f.getlength(shape(x, False)) for x in greedy]
    assert len(greedy) > 1 and gw[-1] < 0.5 * max(gw), f"greedy gave {greedy} with widths {gw}"
    # and the renderer's own choice does not
    _, lines = r._lines(title, int(min(W, H) * 0.14), "bold", max_w, 4)
    lw = [w for _, w in lines]
    assert len(lw) == 1 or lw[-1] >= 0.5 * max(lw), f"balanced gave widths {lw}"


# ---------- a line may not end on a word that is bound to the next one

from gexocreator.video.render import SceneRenderer, ASPECTS, bound_break   # noqa: E402


@pytest.mark.parametrize("words,rtl,expected", [
    (["يوم", "الجمعة"], True, True),          # idafa: a bare noun plus a definite one is one phrase
    (["للنشر", "يوم"], True, False),
    (["في", "البيت"], True, True),            # a preposition carries nothing on its own
    (["و", "لكن"], True, True),               # nor a single-letter particle
    (["القوة", "الهادئة"], True, False),
    (["power", "of"], False, False),          # a line may end on "power"
    (["of", "shipping"], False, True),        # it may not end on "of"
    (["shipping", "on"], False, False),
    (["on", "Fridays"], False, True),
])
def test_a_line_may_not_end_on_a_bound_word(words, rtl, expected):
    assert bound_break(words, 1, rtl) is expected


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,titles", [("en", EN), ("ar", AR)])
def test_no_cover_title_breaks_a_phrase(aspect, lang, titles):
    """The rule the rag must obey: whatever split wins, no line ends on a word the next line needs.
    Checked on the lines the renderer actually chose, because the words carry the meaning."""
    for title in titles:
        W, H = ASPECTS[aspect]
        r = SceneRenderer(W, H, lang)
        _, lines = r._lines(title, int(min(W, H) * 0.14), "bold", int(W * 0.84), 4)
        words = title.split()
        seen = 0
        for shaped, _width in lines[:-1]:
            seen += len(shaped.split())
            assert not bound_break(words, seen, r.rtl), (
                f"{lang} {aspect} {title!r}: the break ends on {words[seen-1]!r}, which the next line needs "
                f"(lines: {[x for _, x in lines]})")


def test_the_case_that_was_wrong_at_2_3():
    """It read القوة الهادئة / للنشر يوم / الجمعة: 'للنشر يوم' says nothing on its own. The phrase
    يوم الجمعة has to stay in one line."""
    title = "القوة الهادئة للنشر يوم الجمعة"
    W, H = ASPECTS["2:3"]
    r = SceneRenderer(W, H, "ar")
    _, lines = r._lines(title, int(min(W, H) * 0.14), "bold", int(W * 0.84), 4)
    counts = [len(shaped.split()) for shaped, _w in lines]
    assert sum(counts) == len(title.split()), f"the lines lost or gained words: {counts}"
    cuts, acc = [], 0
    for c in counts[:-1]:
        acc += c
        cuts.append(acc)
    # "يوم" is the fourth word: a cut there is the break that read as nonsense
    assert 4 not in cuts, f"يوم is still split from الجمعة, line word counts {counts}"
