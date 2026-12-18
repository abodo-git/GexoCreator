"""A blank narration is usually a bad roll, not a refusal: the writer is asked once more for that line.

The parent's words, 2026-12-18: "before settling for silence, ask the model once more for that line. A blank
narration is usually a bad roll, not a refusal; one retry costs a request and saves a scene."

Measured before this: a five-scene Arabic run lost two scenes to blank lines, and each was accepted as silent
on the first blank answer. One extra request per blank line is cheap next to a scene a person sees in the video
and cannot hear.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import pipeline                       # noqa: E402
from gexocreator.core.project import Project, Scene          # noqa: E402


class Writer:
    """A backend whose second answer for a line is the one asked for."""

    def __init__(self, second):
        self.second = second
        self.asked = []
        self.last_usage = {}

    def line_again(self, p, i):
        self.asked.append(i)
        return self.second

    def tts(self, text, voice, out):
        open(out, "wb").write(b"RIFF" + b"\0" * 40)
        return 1.5


def make(scenes):
    p = Project(idea="idea", lang="ar")
    p.scenes = [Scene(title=f"s{i}", narration=n) for i, n in enumerate(scenes)]
    p.voice = "Kore"
    return p


def test_a_blank_line_is_asked_for_once_and_the_answer_is_used(tmp="/tmp/gexo-blank-retry"):
    os.makedirs(tmp, exist_ok=True)
    p = make(["كلام", "", "كلام آخر"])
    w = Writer("سطر جاء في المحاولة الثانية")
    pipeline._voice_lines(p, w, tmp, "", None, None, tag="t")
    assert w.asked == [1], w.asked
    assert p.scenes[1].narration == "سطر جاء في المحاولة الثانية", p.scenes[1].narration
    assert not p.scenes[1].silent_reason


def test_a_second_blank_answer_is_silence_and_the_record_says_so(tmp="/tmp/gexo-blank-retry2"):
    os.makedirs(tmp, exist_ok=True)
    p = make(["كلام", ""])
    w = Writer("")
    pipeline._voice_lines(p, w, tmp, "", None, None, tag="t")
    assert w.asked == [1], w.asked
    assert p.scenes[1].duration == 0
    said = p.scenes[1].silent_reason.lower()
    assert "again" in said or "second ask" in said or "مرة" in said, p.scenes[1].silent_reason
