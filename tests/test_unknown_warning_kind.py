"""A warning this screen cannot explain still has to be said - and said without inventing anything.

The export line maps each check kind to a translated warning, and every kind spec_checks emits today is
mapped. The fallback for anything else was warn_length: an unknown check was worded as "the video is Ns,
platform allows Ms" and formatted with that check's own fields. A kind without seconds and max raised KeyError
inside the click handler (the try there only wraps publish, not the line building), and a kind that happened
to carry those fields told the user about a length problem that does not exist. Same shape as the video bug:
a check the screen cannot render is a check the user never sees.

Pinned here: a known kind is worded exactly as before, an unknown kind gets one neutral sentence in the user's
own language, the raw check kind is never shown to them, and an unknown warning is still a warning - it never
becomes a pass.
"""
import os

from gexocreator.core.i18n import STRINGS, t
from gexocreator.ui.app import warning_sentence

UNKNOWN_EN = "An export check returned a warning this screen can't explain."
UNKNOWN_AR = "ظهر تحذير أثناء فحص التصدير، لكن تفاصيله مش متاحة هنا."


def test_an_unknown_kind_without_length_fields_gets_the_neutral_sentence():
    """The exact shape that raised: a kind the map does not know, carrying no seconds and no max."""
    said = warning_sentence({"kind": "audio", "note": "loudness"}, "en", "Telegram")
    assert said == UNKNOWN_EN, said


def test_the_neutral_sentence_is_the_users_language():
    assert warning_sentence({"kind": "audio"}, "ar", "Telegram") == UNKNOWN_AR


def test_the_raw_kind_is_never_shown_and_no_length_is_invented():
    said = warning_sentence({"kind": "loudness_warning"}, "en", "Telegram")
    assert "loudness_warning" not in said, said
    low = said.lower()
    for invented in ("seconds", "allows", "length", "aspect"):
        assert invented not in low, f"an unknown warning was worded as a {invented} problem: {said}"


def test_an_unknown_warning_is_still_a_warning_and_not_a_pass():
    """An empty sentence would leave the export line saying only 'Exported', which reads as a clean pass."""
    for lang in ("en", "ar"):
        said = warning_sentence({"kind": "something_new"}, lang, "Telegram")
        assert said and said.strip(), f"an unknown warning produced nothing in {lang}"
        assert said != t(lang, "exported"), f"an unknown warning read as a pass in {lang}"


def test_known_warnings_are_unchanged():
    """The guard beside the four above: this change may not reword what already worked."""
    assert warning_sentence({"kind": "length", "seconds": 75, "max": 60}, "en", "Snapchat") == \
        STRINGS["en"]["warn_length"].format(platform="Snapchat", seconds=75, max=60)
    assert warning_sentence({"kind": "aspect", "aspect": "1:1", "ok": "9:16"}, "en", "TikTok") == \
        STRINGS["en"]["warn_aspect"].format(platform="TikTok", aspect="1:1", ok="9:16")
    assert warning_sentence({"kind": "video", "missing": True, "path": "/x"}, "en", "Telegram") == \
        STRINGS["en"]["warn_video"]
    assert warning_sentence({"kind": "tags", "dropped": 1, "limit": 30}, "en", "Telegram") == \
        STRINGS["en"]["warn_tag"].format(platform="Telegram", dropped=1, limit=30)
    assert warning_sentence({"kind": "tags", "dropped": 3, "limit": 30}, "en", "Telegram") == \
        STRINGS["en"]["warn_tags"].format(platform="Telegram", dropped=3, limit=30)


def test_both_languages_carry_the_neutral_sentence():
    for lang in ("en", "ar"):
        text = STRINGS[lang].get("warn_unknown")
        assert text, f"no warn_unknown in {lang}"
        assert "{" not in text, f"warn_unknown in {lang} takes a placeholder no unknown check can fill: {text}"
