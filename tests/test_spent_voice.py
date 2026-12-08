"""صوت انتهى حده اليوم: لا يبدأ تشغيل يعرف أنه سيفشل، ويُقال متى يعود.

قاعدة: رفض يومي واحد يقول متى يعود النموذج. نسيان ذلك بعد إعادة تشغيل يعني استهلاك طلب آخر
لمعرفة الشيء نفسه، وبدء مشروع مثبَّت على ذلك الصوت يعني مشروعاً يموت في سطره الأول.
"""

from __future__ import annotations

import pytest

from gexocreator.core import errors, gemini


@pytest.fixture(autouse=True)
def _fresh_bench(monkeypatch):
    monkeypatch.setattr(gemini, "_COOL", {})


def test_a_bench_expires_on_its_own_clock():
    gemini.bench("m", 1000.0)
    assert gemini.spent_until("m", now=999.0) == 1.0
    assert gemini.spent_until("m", now=1000.0) == 0.0
    assert gemini.spent_until("other", now=999.0) == 0.0
    assert gemini.bench_snapshot(now=999.0) == {"m": 1000.0}
    assert gemini.bench_snapshot(now=1001.0) == {}


def test_a_spent_voice_is_its_own_kind_and_says_when_it_returns():
    e = gemini.SpentVoice("spent", model="gemini-3.8-flash-tts", retry_after=3600)
    assert errors.classify(e) == "spent_voice"
    said = errors.friendly(e)
    assert "no requests left today" in said.lower(), said
    assert "gemini-3.8-flash-tts" not in said, said      # one id, one place: the offer line
    assert "comes back at" in said.lower(), said


def test_a_spent_voice_offers_the_other_voice_with_its_cost():
    e = gemini.SpentVoice("spent", model="gemini-3.8-flash-tts", retry_after=3600)
    offer = errors.switch_offer(e, [0] * 4, "gemini-3.8-flash-tts")
    assert offer and offer["model"] == "gemini-3.8-flash-lite-tts", offer
    assert "4 requests" in offer["text"], offer["text"]
    assert "same wall" not in offer["text"], offer["text"]   # nothing on this card mentions a wall
    assert offer["button"], offer


def test_an_unpinned_run_is_not_refused_by_a_bench():
    """A run with no pinned voice walks the chain, and a benched model sorts last - refusing it here would
    stop a run that would have answered on the other voice."""
    e = gemini.SpentVoice("spent", model="gemini-3.8-flash-tts", retry_after=3600)
    assert errors.switch_offer(e, [0] * 4, "") == {}


def test_an_empty_project_offers_a_switch_that_re_records_nothing():
    """مشروع بلا سطور: لا شيء يُعاد تسجيله. سطر "Switch: 0 requests, every line" يقرأ كعطل في النسخة
    ويقول رقماً لا يعني شيئاً، والزر يبقى لأن التحويل فعلاً يفتح التشغيل الآن بدل الغد."""
    e = gemini.SpentVoice("spent", model="gemini-3.8-flash-tts", retry_after=3600)
    offer = errors.switch_offer(e, [], "gemini-3.8-flash-tts")
    assert offer and offer["button"], offer
    assert "0 requests" not in offer["text"], offer["text"]
    assert "no lines yet" in offer["text"], offer["text"]


def test_the_arabic_empty_offer_says_it_in_one_line():
    e = gemini.SpentVoice("spent", model="gemini-3.8-flash-tts", retry_after=3600)
    offer = errors.switch_offer(e, [], "gemini-3.8-flash-tts", lang="ar")
    assert offer and offer["button"], offer
    assert "لا سطور بعد" in offer["lines"][2], offer["lines"]
    assert "0" not in offer["lines"][2], offer["lines"]
