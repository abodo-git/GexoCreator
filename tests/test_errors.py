from gexocreator.core.errors import classify, friendly


def test_classify():
    assert classify(RuntimeError("HTTP 403: API key not valid")) == "key"
    assert classify(RuntimeError("HTTP 429: quota")) == "quota"
    assert classify(RuntimeError("HTTP 503: busy")) == "busy"
    assert classify(RuntimeError("network: [Errno -2]")) == "net"
    assert classify(RuntimeError("ffmpeg not found on PATH")) == "ffmpeg"
    assert classify(ValueError("boom")) == "other"
    assert "boom" in friendly(ValueError("boom")) and friendly(RuntimeError("HTTP 401"), "ar") != friendly(RuntimeError("HTTP 401"), "en")
