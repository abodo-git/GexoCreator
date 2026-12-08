"""سلسلة الأصوات: لا اسمين يموتان في اليوم نفسه، والاسم الجديد يُجرَّب ويُقرأ فشله.

قاعدة: كل اسم في السلسلة يُجرَّب بالترتيب، وآخر خطأ هو ما يقرأه المستخدم. الاسم الذي
تنتهي صلاحيته يوم 2026-12-18 لا يُترك في السلسلة ليصبح هو السبب الذي يُقرأ؛ يُستبدل
بالاسم الذي تنص صفحة Google نفسها على أنه البديل، ولو لم يُجرَّب هنا بعد - لأن فشله
صار مقروءاً: ModelGone، وجملة تسمّيه، وعرض بديل بكلفته، لا وقفة ولا جسم خام.

والقديم لا يُحذف من الذاكرة: مشروع مسجَّل بصوت منه يبقى يفتح، ويقول صوته، ويأخذ
نفس المسار حين يختفي ذلك الصوت.
"""

from __future__ import annotations

import pytest
from gexocreator.core import errors, gemini

LITE = "gemini-3.8-flash-lite-tts"
OLD_PREVIEWS = ("gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts")


def _gone(model: str):
    return gemini._error(404, f'HTTP 404: {{"error":{{"code":404,"message":"models/{model} is not found '
                              f'for API version v1beta"}}}}')


@pytest.fixture(autouse=True)
def _fresh_cool(monkeypatch):
    monkeypatch.setattr(gemini, "_COOL", {})
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)


def test_the_voice_chain_carries_no_name_that_shuts_down_on_the_eighteenth():
    """Read off https://ai.google.dev/gemini-api/docs/deprecations on 2026-12-08: both previews in the
    chain carry shutdown date December 18, 2026, so the chain as it stands has two names that die the
    same day and a fallback that falls nowhere."""
    assert gemini.TTS_FALLBACKS[0] == "gemini-3.8-flash-tts"
    assert gemini.TTS_FALLBACKS[1] == LITE, gemini.TTS_FALLBACKS
    dying = [m for m in gemini.TTS_FALLBACKS if m in gemini.RETIRED_TTS]
    assert dying == [], f"the chain still tries names with a shutdown date: {dying}"


def test_the_retired_previews_are_still_recognised_as_voices():
    """They leave the chain, not the app: a project recorded with one must not become a text project."""
    assert set(OLD_PREVIEWS) <= set(gemini.RETIRED_TTS)
    assert set(gemini.VOICE_MODELS) == set(gemini.TTS_FALLBACKS) | set(OLD_PREVIEWS)


def test_a_404_from_the_new_voice_ends_the_walk_with_a_sentence_and_an_offer(monkeypatch):
    """The whole point of adding an unproven name: when it fails, the run says which model went and what
    the other one costs, instead of stalling through the rounds and then showing Google's raw body."""
    calls = []

    def call(m):
        calls.append(m)
        if m == LITE:
            raise _gone(LITE)
        raise gemini._error(503, 'HTTP 503: {"error":{"code":503,"message":"overloaded"}}')

    with pytest.raises(gemini.ModelGone) as e:
        gemini._first_ok(gemini.TTS_FALLBACKS, call, rounds=3, sleep=lambda s: None)
    assert e.value.model == LITE, e.value
    assert LITE in calls, calls
    said = errors.friendly(e.value)
    # one id, one place: the sentence does not spell it, the offer line below it does
    assert LITE not in said, said
    assert "no longer available" in said.lower(), said
    offer = errors.switch_offer(e.value, [0] * 6, "gemini-3.8-flash-tts")
    assert offer and offer["model"] == LITE, offer
    assert offer["button"], offer


def test_a_project_pinned_to_a_retired_preview_still_gets_the_offer(monkeypatch):
    """The project keeps the model it recorded. A 404 from that model reaches the same sentence and the
    same offer as any other retired voice - the retired names are out of the chain, not out of the app."""
    old = "gemini-2.5-flash-preview-tts"
    monkeypatch.setattr(gemini, "_post", lambda m, k, body: (_ for _ in ()).throw(_gone(old)))
    monkeypatch.setattr(gemini, "list_models", lambda k: list(gemini.VOICE_MODELS))
    be = gemini.GeminiBackend("stub-key")
    be.pin_voice(old)
    with pytest.raises(gemini.ModelGone) as e:
        be.tts("سطر", "Kore", "/tmp/never.wav")
    assert e.value.model == old, e.value
    assert old not in errors.friendly(e.value), "the id belongs in the offer line, not the sentence"
    offer = errors.switch_offer(e.value, [0] * 3, old)
    assert offer and offer["model"] == "gemini-3.8-flash-tts", offer
    assert offer["button"], offer


def test_one_line_is_one_request_not_one_requests():
    """Measured on the 360px screen of a one-scene project recorded with the retired preview: the card
    said "Switch: 1 requests, every line." A number and its noun have to agree in both languages."""
    offer = errors.switch_offer(gemini._error(404, 'HTTP 404: {"error":{"code":404,"message":'
                                                   '"models/gemini-2.5-flash-preview-tts is not found for '
                                                   'API version v1beta"}}'), [0], "gemini-2.5-flash-preview-tts")
    assert "1 request," in offer["text"], offer["text"]
    assert "1 requests" not in offer["text"], offer["text"]
    ar = errors.switch_offer(gemini._error(404, 'HTTP 404: {"error":{"code":404,"message":'
                                               '"models/gemini-2.5-flash-preview-tts is not found for '
                                               'API version v1beta"}}'), [0], "gemini-2.5-flash-preview-tts",
                             lang="ar")
    assert "طلب واحد" in ar["text"], ar["text"]
