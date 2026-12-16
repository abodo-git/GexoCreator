"""A finished video must survive a temp file that will not delete.

render_video builds the audio track beside the deliverable (`<out>.audio.wav`) and removes it in a `finally`.
On Windows a file another program holds open cannot be deleted, and a read-only temp folder refuses too - so the
cleanup raised out of the finally, replaced the successful return, and the person lost a video that had already
been encoded. The file was on disk and the app said the render failed.
"""
import os

from gexocreator.core.project import Project, Scene
from gexocreator.video import render as render_mod


def _project():
    p = Project(idea="One habit", lang="en", tone="warm", voice="Kore")
    p.title = "Temp File"
    p.scenes = [Scene(title="S1", narration="One line.", duration=1.0)]
    return p


def test_a_wav_that_cannot_be_deleted_does_not_take_the_video_with_it(tmp_path, monkeypatch):
    out = str(tmp_path / "v.mp4")
    real_remove = os.remove

    def boom(path, *a, **k):
        if str(path).endswith(".audio.wav"):
            raise PermissionError(13, "Permission denied")
        return real_remove(path, *a, **k)

    monkeypatch.setattr(render_mod.os, "remove", boom)
    got = render_mod.render_video(_project(), out, fps=4, workers=1)

    assert got == out, got
    assert os.path.exists(out), "the render did not leave a video"
