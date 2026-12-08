"""The switch offer never points at a voice that is already spent for the day.

Measured on the browser gate: with the pinned voice spent and the automatic switch having moved the project
to the other one, the card offered to switch to the voice that had just refused. Pressing it would refuse
again - the second wall the offer exists to avoid - and it also told the user a model he never chose.
"""
from gexocreator.core import errors, gemini
from gexocreator.core.project import Scene


def _spent(monkeypatch, names):
    monkeypatch.setattr(gemini, "spent_until", lambda m: 1.0 if m in names else 0.0)


def _exc(pinned):
    return gemini.SpentVoice("spent voice", model=pinned, retry_after=3600)


def test_the_offer_skips_a_voice_that_is_already_spent(monkeypatch):
    first, second = gemini.TTS_FALLBACKS[0], gemini.TTS_FALLBACKS[1]
    _spent(monkeypatch, {first})
    offer = errors.switch_offer(_exc(second), [Scene(narration="سطر")], second)
    assert offer == {}, offer          # the only alternative is spent, so there is nothing to offer


def test_the_offer_still_appears_when_a_live_voice_is_left(monkeypatch):
    first, second = gemini.TTS_FALLBACKS[0], gemini.TTS_FALLBACKS[1]
    _spent(monkeypatch, set())
    offer = errors.switch_offer(_exc(first), [Scene(narration="سطر")], first)
    assert offer["model"] == second, offer
    assert offer["button"], offer
