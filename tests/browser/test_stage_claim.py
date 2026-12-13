"""A project whose video file is gone must not say "Video ready" on the list.

The record of a promise on the app's own screen: a project stores stage "video" once a render finished, and
nothing looks at the disk again. Lose the mp4 - a moved folder, a cleaned temp dir, a crash between the render
and the save, or the user tidying up - and the projects row still reads "Video ready", the resume card stays
hidden because the stage says the work is done, and the user opens the project to find there is no video. That
is the shape of 42ed4e9 one layer up: the record claims something the disk does not support.

Driven on the real screen: a seeded project with a real video, the file removed, the list re-rendered.
"""
import json
import os

from .harness import seed_project

READY = {"en": "Video ready", "ar": "الفيديو جاهز"}


def _gone(a):
    """Delete the video the seeded project points at, the way a moved or cleaned folder does."""
    projects = sorted(os.listdir(os.path.join(a.home, "projects")))
    data = json.load(open(os.path.join(a.home, "projects", next(p for p in projects if p.endswith(".json"))),
                          encoding="utf-8"))
    video = data["video_path"]
    assert os.path.exists(video), f"the seeded project has no video to lose: {video}"
    os.remove(video)
    return video


def _screen_says(a):
    """The screen's text with every space removed: Flet exposes Arabic labels character by character in some
    builds, so a substring search has to ignore the spaces it inserts."""
    return "".join(" ".join(a.texts()).split())


def test_a_project_whose_video_is_gone_does_not_read_video_ready(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="مشروع بلا فيديو", with_video=True), lang="ar",
                    size={"width": 430, "height": 900})
    a.page.wait_for_timeout(2200)
    assert "".join(READY["ar"].split()) in _screen_says(a), (
        f"the seeded project with its video should read as ready first: {_screen_says(a)[:400]}")
    gone = _gone(a)
    a.click_label("الإعدادات")
    a.page.wait_for_timeout(900)
    a.click_label("المشاريع")
    a.page.wait_for_timeout(1600)
    a.shot("/downloads/stage_claim_missing_video_430x900.png",
           proves="the row for a project whose video file was deleted")
    # the list has to be up before the absence means anything: on the settings screen the word is absent too,
    # so a failed tab press would leave this test green with the claim never checked.
    assert a.has_text("مشروع بلا فيديو"), (
        f"the Projects list never came up, so 'video ready' being absent proves nothing: {a.texts()[:400]}")
    says = _screen_says(a)
    assert "".join(READY["ar"].split()) not in says, (
        f"the row still says {READY['ar']!r} with no video on disk at {gone} - the user opens it and there is "
        f"nothing to watch. Screen: {says[:400]}")
