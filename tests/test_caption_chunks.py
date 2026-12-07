"""A caption chunk is never a single word on screen.

The line-level balancer stops a caption *line* from holding one word. This is the same blemish one level
up: when a sentence splits into chunks and the tail is one word, that word sits alone in the pill for its
whole duration. In portrait the chunk cap is five words, so any six-word sentence splits 5+1 unless the
tail is rebalanced.

The rebalance may not cost the chunker its other rules: every word appears exactly once and in order, no
chunk grows past the cap, and the chunk it borrows from must still end on a word that can carry a break
(not an article, preposition or conjunction, and not punctuation that closes a sentence).
"""
import pytest

from gexocreator.video.render import ASPECTS, FUNCTION_WORDS, SceneRenderer, word_timing


def _bare(word):
    return word.strip("\"'«»“”()[]").strip(".,،؟!?:;؛").lower()


EN = "Start with one simple habit today"
AR = "العادات الصغيرة تتراكم أسرع مما تتوقع"
EN_LONG = "Small habits compound faster than you think"
AR_LONG = "هذا المشهد يشرح جزءا واحدا من ثلاثة"


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,text", [("en", EN), ("ar", AR), ("en", EN_LONG), ("ar", AR_LONG)])
def test_no_caption_chunk_is_a_single_word(aspect, lang, text):
    W, H = ASPECTS[aspect]
    max_words = 5 if H > W else 7
    r = SceneRenderer(W, H, lang)
    timed = word_timing(text, 0.35, 6.0)
    chunks = r._caption_chunks(timed, max_words)
    sizes = [len(c) for c in chunks]
    assert 1 not in sizes, f"{aspect} {lang}: a caption holds one word on its own: {sizes} for {text!r}"


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,text", [("en", EN), ("ar", AR)])
def test_a_rebalanced_tail_keeps_every_word_once_and_in_order(aspect, lang, text):
    W, H = ASPECTS[aspect]
    max_words = 5 if H > W else 7
    r = SceneRenderer(W, H, lang)
    timed = word_timing(text, 0.35, 6.0)
    chunks = r._caption_chunks(timed, max_words)
    flat = [i for c in chunks for i in c]
    assert flat == list(range(len(timed))), f"{aspect} {lang}: words were lost, duplicated or reordered: {chunks}"
    assert all(len(c) <= max_words for c in chunks), f"{aspect} {lang}: a chunk grew past the cap: {chunks}"


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,text", [("en", EN), ("ar", AR)])
def test_the_chunk_a_word_is_borrowed_from_can_still_carry_its_break(aspect, lang, text):
    W, H = ASPECTS[aspect]
    max_words = 5 if H > W else 7
    r = SceneRenderer(W, H, lang)
    timed = word_timing(text, 0.35, 6.0)
    chunks = r._caption_chunks(timed, max_words)
    for k in range(len(chunks) - 1):
        last = timed[chunks[k][-1]][0]
        assert _bare(last) not in FUNCTION_WORDS[lang], (
            f"{aspect} {lang}: chunk {k} ends on the function word {last!r}: {chunks}")
