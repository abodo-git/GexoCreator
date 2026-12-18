"""A title that is the idea typed back is a substitution, and the record has to say so.

Two live Arabic runs tonight (2026-12-18) did not reproduce the echo: the model returned a real title both
times ("أهمية النوم لصحتك" for the idea "لماذا النوم مهم لصحتك"). What they did show is the mechanism that
would produce it: `stage_script` takes the model's title with `or p.idea`, so a title that comes back empty -
or missing - silently becomes the person's own sentence, and nothing anywhere records that the model wrote no
title at all. The same shape as the empty `text_model` and the log full of test noise: a substitution nobody
can see afterwards.

So: an empty title is not a licence to echo the idea. If the model gave no title, the first scene's title is a
better answer (it is short and the model wrote it); if that is missing too, the idea is used and the record
says the idea was used.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.gemini import build_script_prompt   # noqa: E402
from gexocreator.core.pipeline import stage_script        # noqa: E402
from gexocreator.core.project import Project              # noqa: E402

IDEA = "لماذا النوم مهم لصحتك"


class Stub:
    tts_tag = ""

    def __init__(self, script):
        self.last_usage = {"kind": "script", "model": "gemini-3.8-flash"}
        self.usage_calls = []
        self._script = script

    def script(self, idea, lang, tone, n_scenes=5, hook=False, note=""):
        return dict(self._script)


def test_a_missing_title_is_taken_from_the_first_scene_not_from_the_idea():
    p = Project(idea=IDEA, lang="ar")
    stage_script(p, Stub({"title": "   ", "scenes": [
        {"title": "إعادة شحن الدماغ", "narration": "نص"},
        {"title": "إصلاح الجسم", "narration": "نص"}]}), 2)
    assert p.title == "إعادة شحن الدماغ", f"the empty title became {p.title!r}"
    assert getattr(p, "title_source", "") == "scene", getattr(p, "title_source", "<none>")


def test_when_there_is_no_title_anywhere_the_record_says_the_idea_was_used():
    p = Project(idea=IDEA, lang="ar")
    stage_script(p, Stub({"scenes": [{"title": "", "narration": "نص"}, {"narration": "نص"}]}), 2)
    assert p.title == IDEA
    assert getattr(p, "title_source", "") == "idea", (
        "the idea was used as the title and the record does not say so")


def test_a_title_the_model_wrote_is_recorded_as_the_models():
    p = Project(idea=IDEA, lang="ar")
    stage_script(p, Stub({"title": "أهمية النوم لصحتك", "scenes": [
        {"title": "إعادة شحن الدماغ", "narration": "نص"}]}), 1)
    assert p.title == "أهمية النوم لصحتك"
    assert getattr(p, "title_source", "") == "model"


def test_the_prompt_asks_for_a_title_that_is_not_the_topic_repeated():
    """The prompt is written in English and names the language of the output, so the rule has to be there for
    both: what changes between ar and en is the language line, not the instructions."""
    for lang, language in (("ar", "Arabic"), ("en", "English")):
        prompt = build_script_prompt("فكرة", lang, "informative", 3)
        assert f"Language of all text: {language}" in prompt, prompt[:120]
        assert "never the topic repeated" in prompt, (
            f"the {lang} prompt never tells the model the title is not the topic typed back")
