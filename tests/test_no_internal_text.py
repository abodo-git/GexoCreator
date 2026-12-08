"""No internal exception text ever reaches a card.

Found on the browser gate: with every voice in the chain spent, the Arabic quota card printed
"حدث خطأ: no voice model could read this project today" - an internal RuntimeError, in English, inside an
Arabic screen. It reads as a program that broke rather than one that ran out of a daily allowance, and it was
the state a real key was in for a whole day. The rule is general: a card says what happened and what the
person can do, in their language; the technical detail goes to the log.
"""
import re

import pytest

from gexocreator.core import config, errors


class WeirdInternalFailure(Exception):
    pass


TOKEN = "NO_VOICE_MODEL_could_read_this_project_today"


def _card(exc, lang):
    return errors.friendly(exc, lang)


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_a_planted_internal_error_never_puts_its_text_or_its_class_on_the_card(lang, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    said = _card(WeirdInternalFailure(TOKEN), lang)
    assert TOKEN not in said, said
    assert "WeirdInternalFailure" not in said, said
    assert said == errors.ERR[lang]["other"], said


def test_the_arabic_card_carries_no_latin_words_for_an_unknown_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    said = _card(WeirdInternalFailure(TOKEN), "ar")
    assert not re.search(r"[A-Za-z]", said), said


def test_the_detail_goes_to_a_log_the_operator_can_read(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    _card(WeirdInternalFailure(TOKEN), "ar")
    log = tmp_path / "errors.log"
    assert log.exists(), "the technical detail was dropped instead of logged"
    text = log.read_text(encoding="utf-8")
    assert TOKEN in text and "WeirdInternalFailure" in text


def test_the_spent_chain_reads_as_an_allowance_not_a_crash(tmp_path, monkeypatch):
    """The exact state the real key was in: every voice in the chain spent for the day.

    The card has to say the voice allowance comes back, when, and nothing about models the user never
    chose - not an exception, and not an English sentence in an Arabic screen."""
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    from gexocreator.core.gemini import SpentVoice

    exc = SpentVoice("no voice model could read this project today", model="gemini-3.8-flash-lite-tts")
    for lang in ("en", "ar"):
        said = _card(exc, lang)
        assert "no voice model" not in said.lower(), said
        assert "SpentVoice" not in said, said
        assert "gemini" not in said.lower(), f"the card named a model the user never chose: {said}"
        assert errors.ERR[lang]["spent_voice"].split("{")[0].strip() in said, said
