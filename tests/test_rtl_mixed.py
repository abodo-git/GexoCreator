"""Latin words, brackets and currency inside Arabic lines.

Noto Sans Arabic has no Latin letters, brackets or '$': they came out as empty boxes in the video. The
Arabic face now borrows the Latin face for those runs, on one shared baseline, and a line in an Arabic
project reads from the right even when it opens with a Latin word."""
import numpy as np
from PIL import Image, ImageDraw

from gexocreator.video.text import MixedFont, draw_text, font, shape

LINE = "استخدم تطبيق Notion (يوميًا) بسعر $5"


def _ink(f, text):
    img = Image.new("L", (900, 120), 0)
    draw_text(ImageDraw.Draw(img), (10, 20), text, f, 255)
    return np.asarray(img)


def test_an_arabic_line_with_latin_uses_the_latin_face_for_the_latin_runs():
    f = font(40, "regular", LINE)
    assert isinstance(f, MixedFont)
    faces = {t: g for g, t in f.runs(shape(LINE, True))}
    assert any(g is f.latin and "Notion" in t for g, t in f.runs(LINE)), "Notion was not given the Latin face"
    assert any(g is f.latin and "(" in t for g, t in f.runs(LINE)), "the bracket was not given the Latin face"
    assert any(g is f.latin and "$" in t for g, t in f.runs(LINE)), "the dollar sign was not given the Latin face"


def test_the_latin_run_is_drawn_not_a_box():
    """Two different Latin words must not draw identical ink: the Arabic face draws one box for every letter."""
    f = font(40, "regular", "ن")
    a, b = _ink(f, "Notion"), _ink(f, "Wvwxyz")
    n = min(a.shape[1], b.shape[1])
    assert a.sum() > 0 and b.sum() > 0
    assert not np.array_equal(a[:, :n], b[:, :n]), "different Latin words drew the same ink: the face's missing-glyph box"


def test_runs_share_one_baseline():
    f = font(40, "regular", "ن")
    img = Image.new("L", (400, 120), 0)
    d = ImageDraw.Draw(img)
    f.draw(d, (10, 20), "abc نن", 255)
    rows = np.where(np.asarray(img).any(axis=1))[0]
    b = f.bbox(d, "abc")
    assert rows.max() - rows.min() < 60, f"the runs are spread over {rows.max() - rows.min()}px of height; expected < 60"


def test_an_arabic_project_reads_from_the_right_even_when_a_line_opens_in_latin():
    visual = shape("Habits: عادات", True)
    assert "\ufe80" <= visual[0] <= "\ufeff", f"line starts with {visual[0]!r}; the Arabic word should be first (leftmost) in visual order"
    assert shape("Habits: عادات", False).startswith("Habits"), "an Arabic-free base direction must stay as before"
