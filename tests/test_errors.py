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
