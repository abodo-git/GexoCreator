"""A project whose video file is gone must not claim "Video ready".

The record of a promise, on the app's own screen: a project stores `stage: video` once a render finished, and
nothing looks at the disk again. Delete the mp4 - or lose it with a moved folder, a cleaned temp dir, a crash
between the render and the save - and the projects list still says "Video ready", the row still offers to play
it, and the detail screen hides the resume card because the stage says the work is done. The user opens it and
there is no video, exactly the shape of the export-pack defect 42ed4e9 fixed one layer down.

Driven on the real path: a project saved to disk by Project.save, then its video file removed, then loaded the
way the app loads it.
"""
import os

from gexocreator.core.project import Project


def _saved(tmp_path, with_video=True):
    video = tmp_path / "video.mp4"
    if with_video:
        video.write_bytes(b"\x00" * 64)
    p = Project(title="Project", lang="en", aspect="16:9", video_path=str(video), stage="video")
    path = str(tmp_path / "p.json")
    p.save(path)
    return Project.load(path), video


def test_a_project_whose_video_is_gone_does_not_claim_video_ready(tmp_path):
    p, video = _saved(tmp_path, with_video=True)
    os.remove(str(video))
    assert p.stage_claim() != "video", (
        f"the project still says {p.stage_claim()!r} with no video on disk at {video} - the list would show "
        f"'Video ready' and the resume card would stay hidden")


def test_a_project_with_its_video_still_says_video_ready(tmp_path):
    p, _video = _saved(tmp_path, with_video=True)
    assert p.stage_claim() == "video", "a project that really has its video must keep claiming it"


def test_a_project_that_never_rendered_keeps_the_stage_it_reached(tmp_path):
    p, _video = _saved(tmp_path, with_video=True)
    p.stage = "voice"
    assert p.stage_claim() == "voice", p.stage_claim()
