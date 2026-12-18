"""A script that comes back as a bare list of scenes is a script, not a crash.

Measured 2026-12-18 on a five-scene Arabic run in the app: the model answered with a JSON array instead of the
object the prompt asked for, and fit_scene_count did d.get("scenes") on a list -

    AttributeError: 'list' object has no attribute 'get'

- the run stopped, and the card said only "حدث خطأ". The person lost the run to the shape of a JSON document
the app itself had already parsed successfully.

A bare array of scenes is the same information the prompt asked for, wrapped differently; it is read as the
scenes. Anything else that is not an object is refused with a sentence naming what came back, not with an
AttributeError out of the middle of the pipeline.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.gemini import GeminiError, fit_scene_count   # noqa: E402


def test_a_bare_list_of_scenes_is_read_as_the_scenes():
    got = fit_scene_count([{"narration": "a"}, {"narration": "b"}], 5)
    assert isinstance(got, dict) and len(got["scenes"]) == 2, got


def test_a_bare_list_is_still_cut_to_the_count_that_was_asked_for():
    got = fit_scene_count([{"narration": str(i)} for i in range(6)], 2)
    assert len(got["scenes"]) == 2, got


def test_something_that_is_not_a_script_at_all_says_what_came_back():
    with pytest.raises(GeminiError) as e:
        fit_scene_count("just a sentence", 5)
    assert "script" in str(e.value).lower() or "json" in str(e.value).lower(), str(e.value)
