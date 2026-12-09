"""A render that dies part-way must leave nothing at the deliverable path.

The renderer wrote straight to the name the user is given, so a crash at 25% of a 47-second video left a
valid-looking 11-second mp4 called «Four-Gentle-Habits-for-Calmer-Mornings.mp4» in the project folder -
the exact file the app's own "Open folder" button invites the user to play. The project state stayed
honest (stage and video_path untouched), but the folder did not, and nothing in the app would ever tell
them the file they opened was a quarter of their video.
"""
import os

import pytest

from gexocreator.core import pipeline
from gexocreator.core.project import Project, Scene
from gexocreator.core import naming
from gexocreator.video import render as render_mod


def _project(tmp_path):
    p = Project(idea="Four gentle habits", lang="en", tone="warm", voice="Kore")
    p.title = "Atomic Render"
    p.scenes = [Scene(title="S1", narration="One line.", duration=3.0)]
    p.stage = "voice"
    return p


def test_a_render_that_dies_part_way_leaves_nothing_at_the_deliverable_path(tmp_path, monkeypatch):
    p = _project(tmp_path)
    final = naming.video_file(p, str(tmp_path))

    def dies(project, out, progress=None, **kw):
        with open(out, "wb") as f:
            f.write(b"\x00" * 4096)      # what ffmpeg leaves behind when it is killed mid-write
        raise RuntimeError("ffmpeg died at 25%")

    monkeypatch.setattr(render_mod, "render_video", dies)
    monkeypatch.setattr(pipeline, "_cover", lambda project, path: None)
    with pytest.raises(RuntimeError):
        pipeline.stage_video(p, str(tmp_path))
    assert not os.path.exists(final), f"a partial render was left at the deliverable path: {final}"
    leftovers = [n for n in os.listdir(tmp_path) if n.endswith(".part.mp4") or n.endswith(".mp4")]
    assert leftovers == [], f"partial files left behind: {leftovers}"


def test_a_render_that_finishes_puts_the_file_at_the_deliverable_path(tmp_path, monkeypatch):
    p = _project(tmp_path)
    final = naming.video_file(p, str(tmp_path))

    def works(project, out, progress=None, **kw):
        with open(out, "wb") as f:
            f.write(b"done")
        return out

    monkeypatch.setattr(render_mod, "render_video", works)
    monkeypatch.setattr(pipeline, "_cover", lambda project, path: None)
    pipeline.stage_video(p, str(tmp_path))
    assert os.path.exists(final), f"the finished video is not at {final}"
    assert open(final, "rb").read() == b"done"
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".part.mp4")]
    assert p.stage == "video"
