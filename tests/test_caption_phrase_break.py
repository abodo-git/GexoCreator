"""A burned-in caption must not end a line inside an Arabic phrase.

The phrase rule - a preposition, conjunction or single-letter particle carries nothing on its own, and a bare
noun followed by a definite one is one construct - was built for cover titles and for the balanced caption
pass. It never reached the greedy wrap, which is what a caption actually uses when the balanced pass gives up,
and the balanced pass gives up on any chunk over fourteen words.

Measured 2026-12-11 on an eighteen-word Arabic chunk (720x1280, rtl) through `_caption_lines`: at 420, 460,
500, 560 and 620 px the caption lines ended on "يوم" before "الجمعة", on "مع" before "الاصدقاء", on "في"
before "القاهرة", on "على" before "الشاطئ" and on "من" before "ثلاثة" - every one of them a phrase cut in
half, burned into the video at every width tried. The cover path was safe; the captions were not.
"""
from gexocreator.video.render import SceneRenderer, bound_break, font

WORDS = ("هذا المشهد يشرح جزءا واحدا من ثلاثة عن يوم الجمعة في القاهرة مع الاصدقاء على الشاطئ تحت الشمس").split()


def _boundary_breaks(lines, rtl):
    cuts, acc = [], 0
    for line in lines[:-1]:
        acc += len(line)
        cuts.append(acc)
    return [(c, " ".join(WORDS[max(0, c - 1):c + 1])) for c in cuts if bound_break(WORDS, c, rtl)]


def test_a_long_arabic_caption_never_ends_a_line_inside_a_phrase():
    r = SceneRenderer(720, 1280, "ar")
    f = font(40, "bold", " ".join(WORDS))
    assert len(WORDS) > 14, "this chunk has to be one the balanced pass refuses, or it proves nothing"
    bad = {}
    for max_w in (420, 460, 500, 560, 620):
        lines = r._caption_lines(WORDS, f, max_w, 8)
        cut = _boundary_breaks(lines, r.rtl)
        if cut:
            bad[max_w] = cut
    assert not bad, f"caption lines end inside a phrase: {bad}"


def test_the_greedy_wrap_itself_keeps_phrases_whole():
    """The wrap is the thing that has to be right: the balanced pass only ever redistributes its lines."""
    r = SceneRenderer(720, 1280, "ar")
    f = font(40, "bold", " ".join(WORDS))
    for max_w in (420, 500, 620):
        cut = _boundary_breaks(r._wrap(WORDS, f, max_w), r.rtl)
        assert not cut, f"the wrap at {max_w}px ends a line inside a phrase: {cut}"


def test_a_phrase_safe_wrap_does_not_make_the_caption_unfittable():
    """The cap is not `_caption_lines`'s to keep: the caller shrinks the font until the lines fit it. So the
    thing to pin is that a phrase-safe wrap still reaches a fit at the renderer's own floor, rather than
    pushing the chunk past it and leaving the pill covering the frame."""
    r = SceneRenderer(720, 1280, "ar")
    assert r._caption_fits(WORDS), "the phrase-safe wrap left this caption unfittable"


def test_english_captions_are_unchanged_by_the_phrase_rule():
    """The rule is Arabic's. An English caption that ends a line on "of" is ordinary typography."""
    r = SceneRenderer(1280, 720, "en")
    words = "this scene explains one part of three about friday in the city with friends".split()
    f = font(40, "bold", " ".join(words))
    lines = r._wrap(words, f, 420)
    assert " ".join(" ".join(x) for x in lines).split() == words, lines
