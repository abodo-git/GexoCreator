from gexocreator.core.errors import classify, friendly


def test_classify():
    assert classify(RuntimeError("HTTP 403: API key not valid")) == "key"
    assert classify(RuntimeError("HTTP 429: quota")) == "quota"
    assert classify(RuntimeError("HTTP 503: busy")) == "busy"
    assert classify(RuntimeError("network: [Errno -2]")) == "net"
    assert classify(RuntimeError("ffmpeg not found on PATH")) == "ffmpeg"
    assert classify(ValueError("boom")) == "other"
    assert "boom" in friendly(ValueError("boom")) and friendly(RuntimeError("HTTP 401"), "ar") != friendly(RuntimeError("HTTP 401"), "en")


def test_the_messages_say_what_to_do_and_retry_resumes():
    from gexocreator.core.pipeline import MissingKey
    assert classify(MissingKey("missing API key")) == "nokey"
    for exc in (MissingKey("missing API key"), RuntimeError("HTTP 401: API key not valid"),
                RuntimeError("HTTP 429: quota"), RuntimeError("HTTP 503: busy"),
                RuntimeError("network: [Errno -3] temporary failure")):
        en, ar = friendly(exc), friendly(exc, "ar")
        assert ("Retry" in en or "Demo" in en), en
        assert ("إعادة المحاولة" in ar or "التجريبي" in ar), ar
        assert "المفتاح" in ar or "Gemini" in ar, ar


def test_a_rate_limit_names_the_wait_and_an_exhausted_quota_does_not():
    from gexocreator.core.gemini import QuotaError, _error
    short = _error(429, '{"error":{"code":429,"details":[{"@type":"type.googleapis.com/google.rpc.RetryInfo","retryDelay":"34s"}]}}')
    assert isinstance(short, QuotaError) and short.retry_after == 34.0
    assert classify(short) == "quota_wait"
    assert "34 second" in friendly(short) and "Retry" in friendly(short)
    assert "34" in friendly(short, "ar") and "إعادة المحاولة" in friendly(short, "ar")

    day = _error(429, '{"error":{"code":429,"message":"Quota exceeded"}}')
    assert day.retry_after is None and classify(day) == "quota"
    msg = friendly(day)
    assert "daily quota" in msg and "plan and billing" in msg, msg
    assert "minute" not in msg, "a minute is useless when the day is gone"
    assert "الحصة اليومية" in friendly(day, "ar")


def test_a_quota_wait_says_when_it_comes_back_not_how_many_seconds():
    """Requests per day reset at midnight Pacific, which is 10:00 in Cairo in December. Nobody converts
    1550 seconds, so the message names the clock time instead."""
    from gexocreator.core.errors import friendly, reset_local
    from gexocreator.core.gemini import QuotaError

    e = QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                   limit=10, model="gemini-3.8-flash-tts", per_day=True)
    assert reset_local("en"), "no reset time could be computed"
    for lang in ("en", "ar"):
        m = friendly(e, lang)
        assert "1550" not in m and "{" not in m, m
        assert ":" in m, m
