"""The project screen may not offer a video the disk no longer has.

Measured 2026-12-13 on the real screen at 360 (frame /downloads/look_en_project_360.png): a project whose
video file had been deleted showed "Video - Saved in this project" with Play and Open folder under it. The
resume card above it was right ("This project stopped before its video"), and the list row was right ("Voice"),
so the screen carried both the truth and a claim that contradicted it - the stored path was read as if it were
a file. Same family as the "Video ready" stage (5ef65c0): a stored value outliving what it was measured
against.

The frame is the evidence: what the screen said, and what was true.
"""
import json
import os

from .harness import seed_project

KEPT = "Saved in this project"


def _deleted(home):
    p = seed_project(home, title="Deleted video pack", with_video=True)
    proj = json.load(open(p, encoding="utf-8"))
    os.remove(proj["video_path"])
    return [p]


def _real(home):
    return [seed_project(home, title="Real video pack", with_video=True)]


def test_a_deleted_video_is_not_offered(app_factory):
    page = app_factory(seed=_deleted, lang="en", size={"width": 360, "height": 800})
    page.click_label("Deleted video pack")
    # the pack's own screen has to be up first: the list screen has no video row either, so an absence there
    # would pass for a click that opened nothing.
    assert page.wait_for_text("Edit scenes", timeout=8), (
        "the pack's screen never opened, so the missing video row proves nothing: " + page.texts()[:300])
    page.shot("/downloads/video_row_deleted_360.png",
              proves="a project whose video file was deleted says nothing about a saved video")
    assert not page.has_text(KEPT), f"the screen offers a video the disk does not have: {page.texts()[:600]}"


def test_a_real_video_is_still_offered(app_factory):
    """The guard beside it: this may not hide the video row for a pack that has its video."""
    page = app_factory(seed=_real, lang="en", size={"width": 360, "height": 800})
    page.click_label("Real video pack")
    assert page.has_text(KEPT), f"a pack with a real video lost its video row: {page.texts()[:600]}"
