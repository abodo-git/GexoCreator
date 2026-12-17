"""A project says which model wrote its words, the way it says which voice spoke them.

Measured 2026-12-17 on live runs: every project record had `text_model: ""` while the voice side recorded the
model that actually spoke (`gemini-3.8-flash-lite-tts`). The text ladder had moved under the user twice in the
same run - 3.8-flash -> 3.6-flash -> 3.5-flash -> 3.5-flash-lite, each swap announced in a banner that is gone
by the time the video exists. So the record could say which voice spoke and not which model wrote a word of it.

`text_model` stays what it always was: the writer a person pinned, blank meaning the app's default. What is
added is what actually answered, recorded when the script comes back.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import naming                      # noqa: E402
from gexocreator.core.pipeline import stage_script       # noqa: E402
from gexocreator.core.project import Project             # noqa: E402


class Stub:
    """A backend that answers one script and remembers which model answered, like the real one."""

    def __init__(self, model, scenes=2):
        self.last_usage = {"kind": "script", "model": model}
        self._scenes = scenes

    def script(self, idea, lang, tone, n_scenes=5, hook=False, note=""):
        return {"title": "A title", "scenes": [{"narration": f"line {i}", "bullets": []}
                                               for i in range(self._scenes)]}

    tts_tag = ""          # a string, the way the real backend carries it: the project stores it as-is


def test_the_script_stage_records_the_model_that_answered():
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub("gemini-3.6-flash"), 2)
    assert getattr(p, "text_model_used", "") == "gemini-3.6-flash", (
        "the project does not record which model wrote its script, so a finished video cannot say what made "
        f"it: {getattr(p, 'text_model_used', '<no such field>')!r}")


def test_the_saved_record_carries_it(tmp_path):
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub("gemini-3.5-flash-lite"), 2)
    path = naming.save_project(p, str(tmp_path))
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    assert record.get("text_model_used") == "gemini-3.5-flash-lite", (
        f"the saved record does not carry the model that wrote it: {list(record)[:8]}... "
        f"text_model_used={record.get('text_model_used')!r}")


def test_a_later_call_without_a_model_does_not_erase_what_was_recorded():
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub("gemini-3.6-flash"), 2)
    quiet = Stub("")
    stage_script(p, quiet, 2)
    assert getattr(p, "text_model_used", "") == "gemini-3.6-flash", (
        "a second call that named no model wiped the record of the one that wrote the script")
