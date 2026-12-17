"""A scheduled post that fell back to a pack must not be announced as Done.

scheduler.run_due records four outcomes that are not a post: "reminded" (not linked), "reminded_incomplete" (the
pack has nothing to post), "exported" (the account IS linked and the post still fell back to a pack - the platform
refused it, or the shape check stopped it) and "uncertain". ticker_says() maps each to the sentence the ticker
speaks, and it handled every one of them except "exported", which fell through the final line to "done".

So the ticker said "Done" for a post that was never made and for a pack sitting in his folder to post by hand. He
reads Done, does not open the folder, and the post never goes out - the same lie the export screen stopped telling
on 2026-12-11, one path over.
"""
from gexocreator.core.i18n import STRINGS
from gexocreator.ui.app import ticker_says


def _says(key: str, lang: str = "en") -> str:
    return STRINGS[lang][key]


def test_a_post_that_fell_back_to_a_pack_is_not_announced_as_done():
    key = ticker_says("exported")
    assert key != "done", "the ticker says Done for a post that was only exported"
    said = _says(key).lower()
    assert "post it by hand" in said or "not posted" in said or "exported" in said, (
        f"the ticker's sentence for an exported post does not tell him to post it by hand: {said!r}")


def test_the_other_outcomes_keep_their_sentences():
    assert ticker_says("posted") == "done"
    assert ticker_says("reminded") == "reminded"
    assert ticker_says("reminded_incomplete") == "warn_video"
    assert ticker_says("uncertain") == "post_uncertain"
    assert ticker_says("missed") == "post_missed"
    assert ticker_says("failed") == "schedule_failed"


def test_the_sentence_exists_in_both_languages():
    for lang in ("en", "ar"):
        assert _says(ticker_says("exported"), lang)
