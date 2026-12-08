import re

from gexocreator.core.errors import ERR, classify, friendly


def test_classify():
    assert classify(RuntimeError("HTTP 403: API key not valid")) == "key"
    assert classify(RuntimeError("HTTP 429: quota")) == "quota"
    assert classify(RuntimeError("HTTP 503: busy")) == "busy"
    assert classify(RuntimeError("network: [Errno -2]")) == "net"
    assert classify(RuntimeError("ffmpeg not found on PATH")) == "ffmpeg"
    assert classify(ValueError("boom")) == "other"
    # The card never carries the exception's own words: an internal message printed itself into an Arabic
    # card once, and it read as a program that broke rather than one that ran out of an allowance.
    assert "boom" not in friendly(ValueError("boom"))
    assert friendly(ValueError("boom")) == ERR["en"]["other"]
    assert friendly(RuntimeError("HTTP 401"), "ar") != friendly(RuntimeError("HTTP 401"), "en")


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


def test_the_fallback_notice_says_why_and_what_is_next_in_both_languages():
    """The screen has to say a model was swapped while it is happening. Two lines, not one sentence: the
    reason in the user's language, then the two ids alone on their own line, because a bare id inside an
    Arabic sentence is the shape that scrambles in a bidi run and means nothing without its noun."""
    from gexocreator.core.errors import fallback_notice

    busy = "HTTP 503: This model is currently experiencing high demand."
    assert fallback_notice("gemini-3.8-flash", busy, "gemini-3.6-flash", "ar") == (
        "الموديل المطلوب مشغول الآن\ngemini-3.8-flash → gemini-3.6-flash")
    assert fallback_notice("gemini-3.8-flash", "timed out after 20s on gemini-3.8-flash",
                           "gemini-3.6-flash", "ar").startswith("الموديل المطلوب بطيء في الرد\n")
    assert fallback_notice("gemini-3.8-flash", "HTTP 429: quota limit 10",
                           "gemini-3.6-flash", "ar").startswith("الحصة اليومية للموديل انتهت\n")
    assert fallback_notice("gemini-3.8-flash", "HTTP 404: not found", "", "ar").endswith(
        "gemini-3.8-flash → لا يوجد موديل بديل")
    assert fallback_notice("gemini-3.8-flash", busy, "gemini-3.6-flash", "en") == (
        "The model asked for is busy right now\ngemini-3.8-flash → gemini-3.6-flash")
    why, ids = fallback_notice("gemini-3.8-flash", busy, "gemini-3.6-flash", "ar").split("\n")
    assert not any("a" <= ch.lower() <= "z" for ch in why), why
    assert not any("\u0600" <= ch <= "\u06ff" for ch in ids), ids


def test_the_arabic_cap_sentence_ends_at_the_model_role_not_its_id():
    """على 360 ينكسر معرّف الموديل داخل الجملة العربية في منتصفه: "gemini-3.8-" ثم "flash-tts."، وهو
    سطر يصعب قراءته. فالجملة تنتهي بدور النموذج، والاسم يبقى في سطر العرض وحده، حيث لا ينكسر.
    في الإنجليزية يبقى الاسم: هناك يجلس كاملاً في آخر سطر من الجملة، فلا سبب لإزالته."""
    from gexocreator.core.gemini import QuotaError

    e = QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                   limit=10, model="gemini-3.8-flash-tts", per_day=True)
    ar = friendly(e, "ar")
    assert "gemini-3.8-flash-tts" not in ar, ar
    assert "للنموذج الحالي" in ar, ar
    assert "10" in ar, ar
    en = friendly(e, "en")
    assert "gemini-3.8-flash-tts" in en, en


def test_a_spent_text_model_is_not_offered_a_voice_switch():
    """نصٌّ انتهت حصته اليوم ليس سؤال تحويل صوت: زر "تحويل موديل الصوت" لا يصلح شيئاً، لأن الرفض جاء من
    نداء النص. البطاقة كانت تعرض تحويلاً إلى صوت لا علاقة له بالفشل، وهو أسوأ من لا شيء."""
    from gexocreator.core import errors
    from gexocreator.core.gemini import QuotaError

    e = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 1550.0,
                   limit=20, model="gemini-3.8-flash", per_day=True)
    assert errors.switch_offer(e, [0] * 4, "gemini-3.8-flash") == {}
    # وصوتٌ منتهٍ يبقى يعرض التحويل إلى الصوت الآخر
    v = QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                   limit=10, model="gemini-3.8-flash-tts", per_day=True)
    assert errors.switch_offer(v, [0] * 4, "gemini-3.8-flash-tts")["button"]


def test_a_spent_text_model_is_not_offered_a_voice_switch_even_with_a_voice_pinned():
    """الشكل الذي تناديه الشاشة فعلاً: المشروع مثبّت على صوت، والرفض جاء من نداء النص. التحويل المعروض
    هنا يغيّر الصوت ولا يمسّ النص الذي فشل، فيجب ألّا يُعرض."""
    from gexocreator.core import errors
    from gexocreator.core.gemini import QuotaError

    e = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 1550.0,
                   limit=20, model="gemini-3.8-flash", per_day=True)
    assert errors.switch_offer(e, [0] * 4, "gemini-3.8-flash-tts") == {}


def test_a_spent_text_model_offers_the_other_text_model_and_says_the_script_is_written_again(monkeypatch):
    """نصٌّ منتهٍ: التحويل إلى موديل نص آخر يعني كتابة السيناريو من جديد، فالصياغة تختلف. البطاقة تقول
    ذلك ولا تسمّيه إعادة محاولة، وتقول ثمنه وحدّه المجهول."""
    from gexocreator.core import errors, gemini
    from gexocreator.core.gemini import QuotaError
    monkeypatch.setattr(gemini, "_COOL", {})

    e = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 1550.0,
                   limit=20, model="gemini-3.8-flash", per_day=True)
    offer = errors.text_switch_offer(e, lang="en")
    assert offer, "a spent text model with a live alternative got no offer"
    assert offer["model"] != "gemini-3.8-flash", offer
    assert offer["model"] in gemini.TEXT_FALLBACKS, offer
    assert offer["requests"] == 1, offer
    assert "written again" in offer["text"], offer["text"]
    assert "wording will differ" in offer["text"], offer["text"]
    assert "not published" in offer["text"], offer["text"]
    assert offer["button"], offer
    ar = errors.text_switch_offer(e, lang="ar")
    assert "يُكتب السيناريو من جديد" in ar["text"], ar["text"]


def test_a_spent_text_model_with_no_live_alternative_gets_no_offer(monkeypatch):
    """لا بديل حيّ: كل موديلات النص الأخرى مستهلكة اليوم. عرض زر يقود إلى موديل منتهٍ هو نفس العيب."""
    from gexocreator.core import errors, gemini
    from gexocreator.core.gemini import QuotaError
    monkeypatch.setattr(gemini, "_COOL", {m: 10 ** 12 for m in gemini.TEXT_FALLBACKS})

    e = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 1550.0,
                   limit=20, model="gemini-3.8-flash", per_day=True)
    assert errors.text_switch_offer(e) == {}
    # وحدَها واحداً حياً فيعود العرض
    monkeypatch.setattr(gemini, "_COOL", {m: 10 ** 12 for m in gemini.TEXT_FALLBACKS
                                          if m != "gemini-3.5-flash"})
    assert errors.text_switch_offer(e)["model"] == "gemini-3.5-flash"


def test_a_spent_text_model_with_no_live_alternative_says_where_and_when(monkeypatch):
    """البطاقة بلا زر إعدادات وبلا زر تحويل: سطرها الأخير يقول أين يُختار موديل آخر ومتى تعود الحصة،
    وإلا قُرئت كأن التطبيق توقف عن المحاولة."""
    from gexocreator.core import errors, gemini
    from gexocreator.core.gemini import QuotaError
    monkeypatch.setattr(gemini, "_COOL", {m: 10 ** 12 for m in gemini.TEXT_FALLBACKS})

    e = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 1550.0,
                   limit=20, model="gemini-3.8-flash", per_day=True)
    en = errors.text_dead_end(e, "en")
    assert "chosen in Settings" in en, en
    # الوقت مكانه جملة الحصة وحدها: السطر الأخير يقول أين يُختار غيره، لا متى تعود - قيل مرتين
    assert "comes back" not in en and "your time" not in en, en
    ar = errors.text_dead_end(e, "ar")
    assert "الإعدادات" in ar and "بتوقيتك" not in ar, ar

    # وحين يوجد بديل حيّ لا سطر موت: الزر يقول ما يقوله هذا السطر، فوجودهما معاً تناقض
    monkeypatch.setattr(gemini, "_COOL", {})
    assert errors.text_dead_end(e, "en") == ""
    assert errors.text_switch_offer(e, lang="en")["model"]

    # وليس سؤال صوت، ولا سؤال حدّ عابر (بالدقيقة) لأن ذاك انتظار قصير يُقال بالثواني
    v = QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                   limit=10, model="gemini-3.8-flash-tts", per_day=True)
    assert errors.text_dead_end(v, "en") == ""
    burst = QuotaError("HTTP 429: limit: 20, model: gemini-3.8-flash", 42.0,
                       limit=20, model="gemini-3.8-flash", per_day=False)
    assert errors.text_dead_end(burst, "en") == ""


def test_a_voice_refusal_is_not_a_text_switch_question():
    from gexocreator.core import errors
    from gexocreator.core.gemini import QuotaError
    e = QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                   limit=10, model="gemini-3.8-flash-tts", per_day=True)
    assert errors.text_switch_offer(e) == {}
