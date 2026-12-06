import re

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
        # A clock time, whatever this machine's zone is. The exact hour is pinned below, where the
        # instant and the zone are both fixed; here the point is that a time is named at all.
        assert re.search(r"\d\d:\d\d", m), m


def test_the_reset_clock_follows_the_machines_zone_and_both_dst_seasons():
    """The reset is midnight Pacific rendered on this machine's clock, so the string depends on the
    machine and on the season. Four pinned instants, each worked out by hand:

      (a) 2026-12-06 07:34Z, Cairo: Pacific is PST (UTC-8), so midnight Pacific is 08:00Z, which is
          10:00 in Cairo (EET, UTC+2) on the same day as the 09:34 refusal. That is the reading the
          user actually saw.
      (b) 2026-07-10 06:00Z, Cairo: Pacific is PDT (UTC-7) and Cairo is EEST (UTC+3), so 07:00Z is
          still 10:00 in Cairo. Both zones moved, so the same clock time is right for a new reason.
      (c) 2026-03-20 20:00Z, Cairo: the US has moved to PDT and Egypt has not, so 07:00Z is 09:00 in
          Cairo. This is the case a hardcoded "10:00" would have missed on the user's own laptop, in
          the three weeks a year the two zones disagree.
      (d) 2026-12-06 11:27Z, UTC: the CI runner's own clock, which is the string that made the UI test
          red - "08:00 tomorrow". Correct for a UTC machine; the app was never wrong.
    """
    import datetime as dt

    from gexocreator.core.errors import reset_local

    def at(iso, tz):
        return reset_local("en", now=dt.datetime.fromisoformat(iso), tz=tz)

    assert at("2026-12-06T07:34:00+00:00", "Africa/Cairo") == "10:00 today"
    assert at("2026-07-10T06:00:00+00:00", "Africa/Cairo") == "10:00 today"
    assert at("2026-03-20T20:00:00+00:00", "Africa/Cairo") == "09:00 tomorrow"
    assert at("2026-12-06T11:27:00+00:00", "UTC") == "08:00 tomorrow"
    # The same instant in two zones is two different strings: that is the whole point, and it is why
    # the UI test cannot assert one machine's clock time. At 11:27Z the reset is still 10:00 in Cairo,
    # but it is 10:00 the next morning there while a UTC machine calls it 08:00.
    assert at("2026-12-06T11:27:00+00:00", "Africa/Cairo") == "10:00 tomorrow"
