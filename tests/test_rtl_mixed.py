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


def test_a_latin_token_with_a_leading_number_and_hyphen_stays_one_unit():
    for tok in ("2-minute", "5-star", "24-7x"):
        v = shape(f"قاعدة {tok} rule", True)
        assert tok in v, f"{tok!r} was split or reordered: {v!r}"
    assert "\u200e" not in shape("قاعدة 2-minute rule", True), "the direction mark must not reach the drawing code"


def test_brackets_are_mirrored_by_reordering_not_just_balanced():
    """An unbalanced bracket and a bracket around a Latin run show whether mirroring happened."""
    v = shape("و[ب", True)
    assert v[1] == "]" and "[" not in v, f"unbalanced '[' in RTL text should display as ']' in visual order, got {v!r}"
    w = shape("قاعدة (Google Docs) هنا", True)
    assert "(Google Docs)" in w, f"bracket around a Latin run is wrong: {w!r}"


def test_a_bracket_around_a_latin_phrase_at_line_end_is_not_split_or_mirrored():
    v = shape("جهاز iPhone 15 Pro (Docs)", True)
    assert "(Docs)" in v and v.startswith("iPhone 15 Pro"), f"bracketed Latin phrase was split or mirrored: {v!r}"
    w = shape("قاعدة [Google Docs] هنا", True)
    assert "[Google Docs]" in w, f"{w!r}"


def test_a_bracket_pair_split_by_wrapping_keeps_each_half_with_its_latin_word():
    first = shape("قاعدة [2-minute", True)
    second = shape("rule]", True)
    assert second == "rule]", f"closing half of a split pair left its word: {second!r}"
    assert first.startswith("[2-minute") or "[2-minute" in first, f"opening half left its word: {first!r}"
    assert shape("قاعدة (Notion", True).count("(") == 1 and "(Notion" in shape("قاعدة (Notion", True)


def _vis(s):
    """The visual line with the Arabic letters replaced by 'A' so the expected strings read clearly."""
    out = "".join("A" if "\ufb50" <= c <= "\ufeff" else c for c in shape(s, True))
    import re
    return re.sub("A+", "A", out)


def test_nested_brackets_keep_latin_units_whole_and_mirror_the_arabic_ones():
    # worked out by hand from the bidi rules: in an RTL line the right end is the logical start
    assert _vis("قاعدة (Notion [Pro] app) هنا") == "A (Notion [Pro] app) A", "bracketed Latin with a nested pair was split"
    assert _vis("(قاعدة (Notion)) نهاية") == "A ((Notion) A)", "outer pair around Arabic must mirror, inner Latin pair must not"
    assert _vis("قاعدة ([Docs]) هنا") == "A ([Docs]) A"
    assert _vis("استخدم (Notion (Pro)) و[ب]") == "[A]A (Notion (Pro)) A", "an Arabic pair mirrors: '[' at the left end, ']' beside its first word"


def test_a_nested_pair_split_by_wrapping_keeps_each_half_with_its_latin_word():
    """The wrap splits on spaces, so a split pair is always a bracket glued to a word. Worked out by hand
    from the bidi rules: the Latin units stay whole and unmirrored, and a lone bracket beside Arabic is
    mirrored by UAX #9 L4, exactly as a browser shows it."""
    assert _vis("استخدم (Notion [Pro]") == "(Notion [Pro] A", "the opening half left its Latin words"
    assert _vis("app) يوميًا") == "A app)", "the closing half left its Latin word or was mirrored"
    assert _vis("app]) هنا") == "A (app]", "the Latin unit 'app]' must stay whole; the outer closer mirrors"
    assert _vis("قاعدة (المشهد") == "A) A", "a lone opener inside Arabic mirrors (UAX #9 L4)"
    assert _vis("الثاني) هنا") == "A (A", "a lone closer inside Arabic mirrors (UAX #9 L4)"


def test_a_split_pair_keeps_every_bracket_and_every_word():
    """Mirroring moves a bracket from one end to the other, so the count is the invariant that survives a wrap."""
    for a, b in [("استخدم (Notion [Pro]", "app) يوميًا"), ("قاعدة [2-minute", "rule] هنا"), ("قاعدة (المشهد", "الثاني) هنا")]:
        halves, whole = _vis(a) + " " + _vis(b), _vis(a + " " + b)
        for ch in "()[]":
            assert halves.count(ch) == whole.count(ch), f"{ch!r} changed across the wrap of {a!r} + {b!r}: {halves!r} against {whole!r}"
        assert len(halves.split()) == len(whole.split()), f"a word went missing across the wrap of {a!r} + {b!r}"
