"""The progress a person watches advances, and a finished run says 100%.

Measured 2026-12-17 by driving the app and the command line with a live key:

- the UI read "Writing script 0% · 0% of the work" for the whole text stage, at 40 seconds in and still 0%,
  while the model underneath had already been swapped twice;
- the command line's last line on a finished video was "video 98%" in English and "video 97%" in Arabic.

Two different faults with one cause: a stage with a single step reported the fraction 0 and nothing moved it,
and the video stage's last report came from its frame loop rather than from the finished file.

The contract this file holds: a stage that cannot measure itself reports no fraction at all (the caller prints
the stage and nothing else), and the run ends on a report of 1.0 for the video it produced.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.pipeline import run_all          # noqa: E402
from gexocreator.core.project import Project           # noqa: E402


def run_demo(tmp_path, scenes=1):
    seen = []
    p = Project(idea="three tips for better sleep", lang="en", aspect="16:9")
    run_all(p, str(tmp_path), True, lambda step, f: seen.append((step, f)), scenes)
    return p, seen


def test_a_finished_run_reports_the_video_at_100(tmp_path):
    p, seen = run_demo(tmp_path)
    assert p.video_path and os.path.exists(p.video_path), f"no video was produced: {seen[-3:]}"
    last_step, last_f = seen[-1]
    assert last_step == "video", f"the last thing the run said was {last_step!r}, not the video: {seen[-3:]}"
    assert last_f == 1.0, (
        f"a finished video's last progress report was {last_f!r}, so the person watching never sees it "
        f"complete: {seen[-4:]}")


def test_no_stage_claims_zero_and_then_sits_there(tmp_path):
    p, seen = run_demo(tmp_path)
    zero_claims = [(s, f) for s, f in seen if f == 0 and s == "script"]
    assert not zero_claims, (
        "the script stage reported 0% - it has a single step, so that number never moves and the screen "
        f"reads '0% of the work' for the whole wait: {seen[:3]}")


def test_a_stage_that_cannot_measure_itself_reports_no_fraction(tmp_path):
    p, seen = run_demo(tmp_path)
    assert ("script", None) in seen, (
        f"the script stage never said it was working without a number: {seen[:4]}")
