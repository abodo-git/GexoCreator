"""A scene's captions are broken at that scene's own punctuation.

The renderer keeps one object for the whole video and caches the chunking of the last narration it
saw, because the chunker runs on every frame. The cache key was the word count and the first and last
word's time, which two scenes can share: the same number of words in the same scene length gives the
same times when the words are the same length. The second scene then kept the first scene's breaks, so
a caption could end mid-phrase, or leave one word on its own, because of where the *other* scene's
sentences happened to fall. The key now carries the words themselves.
"""
from gexocreator.video.render import ASPECTS, SceneRenderer, word_timing

# Two narrations of the same shape: same word count, and every word the same length, so their timings
# are identical and a key built from counts and times cannot tell them apart. Only the sentence break
# moves, from after the fourth word to after the eighth. The full stop replaces a letter so the length
# of every word, and therefore every time, stays equal.
A = "aaaa bbbb cccc ddd. eeee ffff gggg hhhh iiii jjjj kkkk llll"
B = "aaaa bbbb cccc dddd eeee ffff gggg hhh. iiii jjjj kkkk llll"


def test_a_second_scene_gets_its_own_breaks():
    r = SceneRenderer(*ASPECTS["16:9"], "en")
    a = word_timing(A, 0.3, 6.0)
    b = word_timing(B, 0.3, 6.0)
    assert [t for _, t, _ in a] == [t for _, t, _ in b], "the two narrations must share their timings"
    r._caption_chunks(a, 7)                      # the first scene, which fills the cache
    got = r._caption_chunks(b, 7)                # the second scene, same shape, different sentences
    fresh = SceneRenderer(*ASPECTS["16:9"], "en")._caption_chunks(b, 7)
    assert got == fresh, (
        "the second scene kept the first scene's breaks: "
        f"{[[b[i][0] for i in c] for c in got]} instead of {[[b[i][0] for i in c] for c in fresh]}")


def test_the_caption_after_a_sentence_break_starts_at_the_next_sentence():
    r = SceneRenderer(*ASPECTS["16:9"], "en")
    a = word_timing(A, 0.3, 6.0)
    b = word_timing(B, 0.3, 6.0)
    r._caption_chunks(a, 7)
    chunks = r._caption_chunks(b, 7)
    assert len(chunks) == 2, f"the second scene is broken into {len(chunks)} captions: {[len(c) for c in chunks]}"
    first = [b[i][0] for i in chunks[0]]
    second = [b[i][0] for i in chunks[1]]
    assert first[-1] == "gggg", f"the first caption of the second scene is {first}"
    assert second[0] == "hhh.", f"the second caption of the second scene starts at {second[0]}"
