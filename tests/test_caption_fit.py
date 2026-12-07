"""A caption the chunker hands the renderer must fit the caption box.

The renderer caps a caption at 3 lines in portrait and 2 in landscape, shrinks the type to 0.62 of
its base size when it must, and if the words still do not fit it shows only the lines around the
spoken word. That last fallback means the pill changes content mid-caption: words the viewer has
already read vanish and the block jumps. It should never be reached, so the chunker has to break a
run of long words into captions that fit rather than leave the renderer to rescue it.
"""
import pytest

from gexocreator.video.render import ASPECTS, SceneRenderer, font, word_timing

EN = "internationalization responsibilities extraordinarily uncharacteristically misunderstandings counterproductive characteristics incomprehensible".split()
AR = "المسؤوليات الاستثنائية التي واجهتها المؤسسات الحكومية والاجتماعية بشكل غير مسبوق والاستثنائي".split()


def _caption_box(r):
    size0 = int(min(r.H * 0.052, r.W * 0.058))
    return size0, r.W * 0.84, (3 if r.H > r.W else 2)


def _lines_at_floor(r, words):
    """The lines the renderer ends up with after it has shrunk the type as far as it goes."""
    size0, max_w, max_lines = _caption_box(r)
    f = font(size0, "bold")
    lines = r._caption_lines(words, f, max_w, max_lines)
    while len(lines) > max_lines and f.size > int(size0 * 0.62):
        f = font(f.size - 2, "bold")
        lines = r._caption_lines(words, f, max_w, max_lines)
    return lines, max_lines


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,words", [("en", EN), ("ar", AR)])
def test_every_caption_fits_without_the_renderer_having_to_window_it(aspect, lang, words):
    W, H = ASPECTS[aspect]
    r = SceneRenderer(W, H, lang)
    timed = word_timing(" ".join(words), 0.3, 0.3 + 0.32 * len(words))
    chunks = r._caption_chunks(timed, 5 if H > W else 7)
    for c in chunks:
        chunk_words = [w for w, _, _ in timed[c[0]:c[-1] + 1]]
        lines, max_lines = _lines_at_floor(r, chunk_words)
        assert len(lines) <= max_lines, (
            f"{aspect} {lang}: the chunker returned {len(chunk_words)} words that need {len(lines)} lines "
            f"at the smallest type, over the {max_lines}-line box, so the renderer would window it: {chunk_words}")


@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_a_split_caption_keeps_every_word_once_and_in_order(aspect):
    W, H = ASPECTS[aspect]
    r = SceneRenderer(W, H, "en")
    timed = word_timing(" ".join(EN), 0.3, 0.3 + 0.32 * len(EN))
    chunks = r._caption_chunks(timed, 5 if H > W else 7)
    assert [i for c in chunks for i in c] == list(range(len(EN)))
