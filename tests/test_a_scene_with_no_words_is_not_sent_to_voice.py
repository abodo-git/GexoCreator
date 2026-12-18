"""A scene with no words is never sent to the voice API as an empty string.

Measured 2026-12-18 on a five-scene Arabic run in the app: after two lines were voiced the run stopped and the
card said only "حدث خطأ" - an error occurred. The app's own log had the cause the card could not name:

    gexocreator.core.gemini.GeminiError: HTTP 400: {"code": 400, "message": "Input string cannot be empty.",
    "status": "INVALID_ARGUMENT"}

A scene came back from the model with an empty narration, and the voice stage asked the API to read the empty
string. The API refused, the run stopped, and the person was told nothing useful - while the app knew exactly
what had happened.

A blank line has nothing to voice: no request is owed, no money is owed, and the scene's own silence is a fact
about the script, not a network failure.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.pipeline import stage_voice      # noqa: E402
from gexocreator.core.project import Project, Scene    # noqa: E402


class Backend:
    tts_tag = ""
    last_usage = {"model": "gemini-3.8-flash-tts"}
    usage_calls = []

    def __init__(self):
        self.asked = []

    def tts(self, text, voice, out):
        self.asked.append(text)
        if not (text or "").strip():
            raise RuntimeError('HTTP 400: Input string cannot be empty.')
        import wave
        with wave.open(out, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"\0\0" * 2400)
        return 0.1


def test_an_empty_line_is_not_asked_of_the_voice_api(tmp_path):
    p = Project(idea="فكرة", lang="ar")
    p.scenes = [Scene(narration="سطر أول"), Scene(narration="   "), Scene(narration="سطر ثالث")]
    b = Backend()
    stage_voice(p, b, str(tmp_path))
    assert b.asked == ["سطر أول", "سطر ثالث"], f"the voice API was asked to read: {b.asked!r}"
    assert p.scenes[1].duration == 0, f"the blank scene got a duration: {p.scenes[1].duration}"
    assert getattr(p.scenes[1], "silent_reason", ""), (
        "the blank scene is silent and the record does not say why - a silent scene nobody can account for")
