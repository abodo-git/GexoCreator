"""نموذج مسحوب: يُقال باسمه، ويُعرض البديل بكلفته، ولا يُحوَّل شيء بغير إذن.

قاعدة: المشروع يسجّل النموذج الذي سجّل صوته. إذا لم يعد ذلك النموذج موجوداً فالمشروع
لا يُسجَّل بصوت آخر من تلقاء نفسه: الصوت الذي عنده يضيع، والقرار قراره. والتعويض
يُعرض بكلفته الحقيقية مقابل حد النموذج البديل، أو يُقال إنه لا يتسع اليوم بدل زر يفشل.
"""

from __future__ import annotations

import pytest
from gexocreator.core import errors, gemini

VOICE_404 = ('HTTP 404: {"error":{"code":404,"message":"models/gemini-3.1-flash-tts-preview is not found '
             'for API version v1beta"}}')
TEXT_404 = ('HTTP 404: {"error":{"code":404,"message":"models/gemini-3.6-flash is not found for API '
            'version v1beta"}}')


def test_a_404_that_names_a_model_is_its_own_kind():
    assert errors.classify(gemini._error(404, VOICE_404)) == "model_gone"
    assert errors.classify(gemini._error(404, TEXT_404)) == "model_gone"


def test_the_voice_sentence_does_not_spell_the_id():
    """The id appeared inside the sentence and broke mid-word at 360px - "gemini-2.5-flash-preview-"
    then "tts." - and the full stop on the second half read like the end of a sentence. One id, one
    place: the offer block, on its own line, where it cannot wrap badly."""
    said = errors.friendly(gemini._error(404, VOICE_404))
    assert "gemini-3.1-flash-tts-preview" not in said, said
    assert "something went wrong" not in said.lower(), said
    assert "no longer available" in said.lower(), said
    assert "Nothing was lost" in said, said


def test_a_retired_text_model_is_the_same_kind_and_says_so():
    said = errors.friendly(gemini._error(404, TEXT_404))
    assert "gemini-3.6-flash" in said, said
    assert "something went wrong" not in said.lower(), said
    assert errors.switch_offer(gemini._error(404, TEXT_404), [1, 2], "gemini-3.6-flash") == {}


def test_a_retired_voice_model_offers_the_switch_with_its_cost():
    offer = errors.switch_offer(gemini._error(404, VOICE_404), [0] * 8, "gemini-3.1-flash-tts-preview",
                                {"gemini-3.8-flash-tts": 10})
    assert offer, offer
    assert offer["model"] and offer["model"] != "gemini-3.1-flash-tts-preview"
    assert offer["requests"] == 8
    assert "8" in offer["text"] and "10" in offer["text"], offer["text"]
    assert offer["button"], offer


def test_a_switch_that_cannot_fit_is_said_not_offered():
    """Fourteen lines against a ten-a-day cap: accepting would die partway and leave the project in two
    voices, which is the exact outcome the pin exists to prevent."""
    offer = errors.switch_offer(gemini._error(404, VOICE_404), [0] * 14, "gemini-3.1-flash-tts-preview",
                                {"gemini-3.8-flash-tts": 10})
    assert offer, offer
    assert not offer.get("button"), offer
    assert "14" in offer["text"] and "10" in offer["text"], offer["text"]
    assert "cannot" in offer["text"].lower() or "not fit" in offer["text"].lower(), offer["text"]


def test_nothing_is_switched_by_building_the_offer():
    """The offer is data. The project keeps the model it was recorded with until the user answers."""
    project_voice = "gemini-3.1-flash-tts-preview"
    offer = errors.switch_offer(gemini._error(404, VOICE_404), [0] * 3, project_voice, {"gemini-3.8-flash-tts": 10})
    assert project_voice == "gemini-3.1-flash-tts-preview"
    assert offer["model"] != project_voice


def test_the_text_sentence_names_the_id_and_points_at_settings():
    """A text model has no voice to re-record, so there is no offer block to carry the id: the sentence
    keeps it, and the way out is the screen the card already has, named as the button is named."""
    said = errors.friendly(gemini._error(404, TEXT_404))
    assert "gemini-3.6-flash" in said, said
    assert "Settings" in said, said
    assert "text model" in said.lower(), said
    assert "something went wrong" not in said.lower(), said


def test_the_gone_offer_does_not_point_at_a_wall():
    """Written for the daily-cap card, where the wall is what just stopped the reader. On the retired
    model card nothing mentions a wall, so the sentence pointed at something he never saw."""
    offer = errors.switch_offer(gemini._error(404, VOICE_404), [0] * 3, "gemini-3.1-flash-tts-preview")
    assert "same wall" not in offer["text"], offer["text"]
    assert "may have one" in offer["text"], offer["text"]
