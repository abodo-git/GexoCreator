"""حصة يومية منتهية ليست ازدحاماً: تُقال كما هي، ولا يُستهلك بها بقية الحصة.

قاعدة: 429 يقول "per day" يعني أن هذا النموذج انتهى يومه. لا نموذج آخر ولا دقيقة أخرى
تُصلح ذلك، فالمشي إلى النموذج التالي يستهلك حصة نماذج أخرى (الحد لكل نموذج على حدة)
وينتهي بأن يقول للمستخدم "Gemini مشغول، أعد المحاولة" على حصة لن تعود قبل منتصف الليل.
"""

from __future__ import annotations

import pytest
from gexocreator.core import errors, gemini

DAY = ('HTTP 429: {"error":{"code":429,"message":"You exceeded your current quota",'
       '"status":"RESOURCE_EXHAUSTED","details":[{"@type":"type.googleapis.com/google.rpc.QuotaFailure",'
       '"violations":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},'
       '{"@type":"type.googleapis.com/google.rpc.RetryInfo","retryDelay":"26m0s"}]}} '
       'requests per day limit exceeded, limit: 10, model: gemini-3.8-flash-tts')
BURST = ('HTTP 429: {"error":{"code":429,"message":"You exceeded your current quota",'
         '"status":"RESOURCE_EXHAUSTED","details":[{"@type":"type.googleapis.com/google.rpc.RetryInfo",'
         '"retryDelay":"7s"}]}} requests per minute limit exceeded, limit: 15, model: gemini-3.8-flash')


@pytest.fixture(autouse=True)
def _fresh_cool(monkeypatch):
    monkeypatch.setattr(gemini, "_COOL", {})


def test_a_daily_quota_stops_the_walk_after_one_request():
    """Nine requests from one action was the measurement: three models, three rounds. A daily cap is not
    fixed by another model, and every extra request spends another model's allowance."""
    calls = []

    def call(m):
        calls.append(m)
        raise gemini._error(429, DAY)

    with pytest.raises(gemini.QuotaError) as e:
        gemini._first_ok(["a-flash", "b-flash", "c-flash"], call, rounds=3, sleep=lambda s: None)
    assert calls == ["a-flash"], calls
    assert e.value.per_day is True
    assert [a["model"] for a in e.value.attempts] == ["a-flash"]


def test_a_spent_daily_cap_is_not_reported_as_an_overload():
    """The budget running out used to replace the quota error with "timed out waiting for a model", which
    classifies as busy and tells the user to press Retry - on an allowance that cannot come back today."""
    now = [0.0]

    def clock():
        return now[0]

    def call(m):
        now[0] += 100          # one call is already longer than the whole budget
        raise gemini._error(429, DAY)

    with pytest.raises(gemini.GeminiError) as e:
        gemini._first_ok(["a-flash", "b-flash"], call, rounds=3, sleep=lambda s: None,
                         budget=90.0, clock=clock)
    said = errors.friendly(e.value)
    assert errors.classify(e.value) == "quota_wait", (errors.classify(e.value), said)
    assert "overloaded" not in said.lower(), said
    assert "daily" in said.lower(), said


def test_a_per_minute_429_still_moves_to_the_next_model():
    """A burst limit is a short wait, and the next model may answer now: that walk stays."""
    calls = []

    def call(m):
        calls.append(m)
        if m == "a-flash":
            raise gemini._error(429, BURST)
        return {"ok": m}

    assert gemini._first_ok(["a-flash", "b-flash"], call, rounds=1, sleep=lambda s: None) == {"ok": "b-flash"}
    assert calls == ["a-flash", "b-flash"], calls


def test_a_daily_exhausted_model_is_benched_until_its_reset():
    """Five minutes of bench is not a day: a Retry inside the day must fail fast with the real reason
    instead of walking the chain again."""
    def call(m):
        raise gemini._error(429, DAY)

    before = __import__("time").time()
    with pytest.raises(gemini.QuotaError):
        gemini._first_ok(["a-flash"], call, rounds=1, sleep=lambda s: None)
    assert gemini._COOL["a-flash"] - before >= 1500, gemini._COOL["a-flash"] - before


def test_the_quota_id_names_a_daily_cap_without_the_words():
    """Matching the words "per day" works until the body is phrased differently, and then it fails in the
    direction of walking. The violation id says it plainly."""
    body = ('HTTP 429: {"error":{"code":429,"status":"RESOURCE_EXHAUSTED","details":['
            '{"violations":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}')
    e = gemini._error(429, body)
    assert e.per_day is True, e.per_day
    burst = gemini._error(429, BURST)
    assert burst.per_day is False, burst.per_day


def test_the_cap_and_the_model_are_said_to_the_user():
    """The 429 body names the cap and the model; the screen should not make the user guess either."""
    said = errors.friendly(gemini.QuotaError("HTTP 429", 1560.0, limit=10, model="gemini-3.8-flash-tts",
                                             per_day=True))
    assert "10" in said, said
    assert "gemini-3.8-flash-tts" in said, said
