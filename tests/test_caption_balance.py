"""A caption's lines are balanced, and the spoken-word highlight still walks them in order.

A greedy wrap leaves the tail of a chunk on its own line: "This scene explains one part of" / "three".
Nothing is clipped and nothing collides, but a viewer reads a one-word line as a mistake. The balance
redistributes the same words over the same number of lines, so it may not make the pill taller or wider
than the wrap it replaces, and it may not disturb which word is lit while the caption is being spoken.

The frames here are decoded, not assumed: the lit word is found by the accent colour, and the pill is
found by the ink it leaves on a plain background.
"""
import numpy as np
import pytest
from PIL import Image

from gexocreator.video import render as render_mod
from gexocreator.video.render import ASPECTS, SceneRenderer
from gexocreator.video.text import shape

ACCENT = (255, 196, 61)
DEMO = "This scene explains one part of three".split()


def _timed(words, span=0.4):
    return [(w, span * i, span * i + span - 0.02) for i, w in enumerate(words)]


def _draw(monkeypatch, r, timed, t):
    """Every word the caption actually drew, in drawing order, with its colour and baseline row."""
    seen = []
    real = render_mod.draw_text

    def record(d, xy, txt, f, col):
        seen.append({"text": txt, "col": tuple(col), "xy": xy})
        return real(d, xy, txt, f, col)

    monkeypatch.setattr(render_mod, "draw_text", record)
    r._captions(Image.new("RGBA", (r.W, r.H), (0, 0, 0, 0)), timed, t, ACCENT)
    monkeypatch.undo()
    return seen


def _lines(seen):
    """Group the drawn words into lines by the row they were drawn on, keeping drawing order."""
    lines = []
    for item in seen:
        if lines and abs(item["xy"][1] - lines[-1][0]["xy"][1]) < 2:
            lines[-1].append(item)
        else:
            lines.append([item])
    return lines


def _lit(seen):
    return [item["text"] for item in seen if item["col"][:3] == ACCENT]


def test_no_caption_line_is_left_with_a_single_word(monkeypatch):
    W, H = ASPECTS["1:1"]
    r = SceneRenderer(W, H, "en")
    timed = _timed(DEMO)
    seen = _draw(monkeypatch, r, timed, 1.0)
    lines = _lines(seen)

    assert sum(len(ln) for ln in lines) == len(DEMO), "the caption dropped or duplicated a word"
    assert [it["text"] for ln in lines for it in ln] == [shape(w) for w in DEMO], (
        "the words are no longer drawn in the order they are spoken")
    short = [[it["text"] for it in ln] for ln in lines if len(ln) < 2]
    assert not short, f"a line was left with one word: {short}"


def test_the_balanced_pill_stays_inside_the_frame_and_clear_of_the_bars(monkeypatch):
    W, H = ASPECTS["1:1"]
    r = SceneRenderer(W, H, "en")
    timed = _timed(DEMO)
    plain = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    drawn = r._captions(Image.new("RGBA", (W, H), (0, 0, 0, 0)), timed, 1.0, ACCENT)
    a = np.asarray(drawn.convert("RGB")).astype(int)
    p = np.asarray(plain.convert("RGB")).astype(int)
    changed = np.abs(a - p).sum(axis=2) > 12
    rows = np.where(changed.any(axis=1))[0]
    cols = np.where(changed.any(axis=0))[0]
    assert rows.size and cols.size, "no caption was drawn"
    sc = __import__("gexocreator.core.project", fromlist=["Scene"]).Scene(
        title="Start Ridiculously Small",
        bullets=["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"])
    bars_last_row = int(r.layout(sc)["bars"][0] + 0.35 * r.layout(sc)["bar_h"])
    assert rows.min() >= bars_last_row, (
        f"the pill starts at row {rows.min()} but the bars end at row {bars_last_row}")
    assert cols.min() >= 0 and cols.max() <= W - 1, (
        f"the pill spans columns {cols.min()}..{cols.max()} of a {W}px frame")
    assert (cols.max() - cols.min()) <= W * 0.98


def test_the_highlight_walks_the_balanced_lines_word_by_word(monkeypatch):
    W, H = ASPECTS["1:1"]
    r = SceneRenderer(W, H, "en")
    timed = _timed(DEMO)
    lit_order, layouts = [], []
    for i, (_, s, e) in enumerate(timed):
        seen = _draw(monkeypatch, r, timed, (s + e) / 2)
        lit = _lit(seen)
        assert lit == [shape(DEMO[i])], (
            f"at the time of {DEMO[i]!r} the accent was on {lit!r}, so the highlight left the spoken word")
        layouts.append([[it["text"] for it in ln] for ln in _lines(seen)])
        lit_order.append(lit[0])
        short = [ln for ln in layouts[-1] if len(ln) < 2]
        assert not short, f"while {DEMO[i]!r} was spoken a line was left with one word: {short}"

    assert lit_order == [shape(w) for w in DEMO], "the highlight did not walk the chunk from first word to last"
    assert all(lo == layouts[0] for lo in layouts), (
        f"the break moved as the caption was spoken: {layouts}")
