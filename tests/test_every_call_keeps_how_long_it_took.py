"""Every call keeps how long it took, taken at the call, so the ladder's cost comes from real runs.

Measured 2026-12-18 while answering "would starting at the model that answers shorten the first minute": the
per-call record named the model of every call and timed none of them, so the app could not say where a run's
first minute went. I had to time the ladder from outside to get a number at all, and a benchmark written
outside the app is not the app's own evidence.

The seconds are taken around the request itself - not the whole stage - so a slow call is the call's own
fault and a slow stage made of many calls is visible as many calls.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import gemini                        # noqa: E402

_ORIGINAL_POST = gemini._post


def test_a_call_records_its_own_seconds(monkeypatch):
    def slow_post(model, key, body, timeout=20):
        time.sleep(0.12)
        return {"candidates": [{"content": {"parts": [{"text": '{"scenes": [{"narration": "a"}]}'}]}}],
                "usageMetadata": {"totalTokenCount": 12}}

    monkeypatch.setattr(gemini, "_post", slow_post)
    b = gemini.GeminiBackend("key", text_model="m-1")
    b.script("idea", "en", "informative", 5)
    calls = [c for c in b.usage_calls if c.get("kind") == "script"]
    assert calls, b.usage_calls
    assert "seconds" in calls[-1], calls[-1]
    assert calls[-1]["seconds"] >= 0.1, calls[-1]["seconds"]


def test_the_seconds_are_written_into_the_project_record_and_read_back(tmp="/tmp/gexo-call-seconds"):
    """The record on disk is what a person's project carries, so the check reads the file back."""
    import time as _t
    from gexocreator.core.project import Project

    def slow_post(model, key, body, timeout=20):
        _t.sleep(0.12)
        return {"candidates": [{"content": {"parts": [{"text": '{"scenes": [{"narration": "a"}]}'}]}}],
                "usageMetadata": {"totalTokenCount": 12}}

    os.makedirs(tmp, exist_ok=True)
    gemini._post = slow_post
    try:
        b = gemini.GeminiBackend("key", text_model="m-1")
        b.script("idea", "en", "informative", 5)
    finally:
        gemini._post = _ORIGINAL_POST
    p = Project(idea="idea", lang="en")
    p.usage = b.usage_calls          # the project field the record is written into
    path = os.path.join(tmp, "record.json")
    p.save(path)
    back = json.load(open(path, encoding="utf-8"))
    rows = back.get("usage") or []
    assert rows and "seconds" in rows[-1], rows
    assert rows[-1]["seconds"] >= 0.1, rows[-1]
