"""While the text ladder walks, the progress line moves - the swap is not only a banner that comes and goes.

Measured 2026-12-18 on a default five-scene run: "Writing script 0%" at 16s, 31s, 52s and 72s while the model
underneath was swapped three times (3.8-flash -> 3.6-flash -> 3.5-flash -> 3.5-flash-lite). Each swap showed as
a banner that disappeared; the number that is supposed to say how far the work has got stayed at zero for the
whole first minute. A person watching that has no way to tell a slow model from a stuck app.

The script is one request, so there is no fraction of the work to show - but there is a fraction of the ladder,
and that is real: two of four models given up on is half of the waiting this stage will do.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import pipeline                    # noqa: E402
from gexocreator.core.project import Project             # noqa: E402


class Ladder:
    """A backend that gives up on two models, the way the live one did, then answers."""

    text_models = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
    tts_tag = ""
    usage_calls = []
    last_usage = {"kind": "script", "model": "gemini-3.5-flash-lite"}

    def __init__(self):
        self.on_fallback = None

    def script(self, idea, lang, tone, n_scenes=5, hook=False, note=""):
        for m, nxt in (("gemini-3.8-flash", "gemini-3.6-flash"), ("gemini-3.6-flash", "gemini-3.5-flash")):
            if self.on_fallback:
                self.on_fallback(m, "slow to answer", nxt)
        return {"title": "A title", "scenes": [{"narration": "one"}, {"narration": "two"}]}


def test_the_script_stage_reports_how_far_down_the_ladder_it_is(monkeypatch):
    seen = []
    monkeypatch.setattr(pipeline, "get_backend", lambda *a, **k: Ladder())
    monkeypatch.setattr(pipeline, "stage_proof", lambda p, b, **k: p)
    monkeypatch.setattr(pipeline, "stage_voice", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "stage_video", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.naming, "save_project", lambda p, w: "")
    p = Project(idea="an idea", lang="en")
    pipeline.run_all(p, "/tmp/nowhere", demo=False, progress=lambda step, f: seen.append((step, f)))
    script_fractions = [f for step, f in seen if step == "script" and f is not None]
    assert len(script_fractions) >= 2, (
        f"the script stage never moved while the ladder walked: {seen!r}")
    assert script_fractions == sorted(script_fractions), script_fractions
    assert all(0 < f < 1 for f in script_fractions), script_fractions


def test_the_swap_still_reaches_the_screen_as_well(monkeypatch):
    told = []
    monkeypatch.setattr(pipeline, "get_backend", lambda *a, **k: Ladder())
    monkeypatch.setattr(pipeline, "stage_proof", lambda p, b, **k: p)
    monkeypatch.setattr(pipeline, "stage_voice", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "stage_video", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.naming, "save_project", lambda p, w: "")
    p = Project(idea="an idea", lang="en")
    pipeline.run_all(p, "/tmp/nowhere", demo=False, progress=lambda s, f: None,
                     on_fallback=lambda m, r, n: told.append((m, r, n)))
    assert len(told) == 2, f"the banner path was starved by the progress change: {told!r}"
