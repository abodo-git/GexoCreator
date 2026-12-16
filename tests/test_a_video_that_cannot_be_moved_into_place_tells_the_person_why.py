"""The last step of a render is a rename, and its failure must reach the screen as words.

`_render_atomically` renders to a part file and moves it onto the video's name. That move is the one write in
the render that destroys what was there, and it is the one a full disk or a locked file is most likely to
refuse. Nothing in the pipeline catches it on purpose: it has to travel to the caller that reports - the app's
render action, which shows `friendly(ex)`, and the host's worker, which records the job as failed.

That claim is in docs/VERIFICATION.md and nothing tested it. This does: the real `_render_atomically`, a real
part file, the move refused, and the sentence the person is shown asserted exactly. If the exception is
swallowed anywhere on the way - the tempting fix, since the video part is already written - this fails.
"""
import os

import pytest

from gexocreator.core import pipeline
from gexocreator.core.errors import friendly
from gexocreator.core.project import Project, Scene

DISK_EN = "Could not write to the project folder. Check free space and permissions, then press Retry."


def _project():
    p = Project(idea="one habit", lang="en", tone="warm", voice="Kore")
    p.title = "Move Fails"
    p.scenes = [Scene(title="S1", narration="one line", duration=1.0)]
    return p


def test_a_move_that_is_refused_reaches_the_screen_as_words(tmp_path, monkeypatch):
    out = str(tmp_path / "v.mp4")

    def writes_the_part(project, part, progress=None, **kw):
        with open(part, "wb") as f:          # the render itself succeeds
            f.write(b"frames")
        return part

    monkeypatch.setattr("gexocreator.video.render.render_video", writes_the_part)

    real_replace = os.replace

    def refuses(src, dst, *a, **k):
        if str(dst).endswith(".mp4"):
            raise OSError(28, "No space left on device")
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(os, "replace", refuses)

    with pytest.raises(OSError) as caught:
        pipeline.stage_video(_project(), str(tmp_path))

    said = friendly(caught.value, "en")
    assert said == DISK_EN, f"the screen would say {said!r}"


def test_the_part_file_is_not_left_behind_when_the_move_is_refused(tmp_path, monkeypatch):
    """A refused move must not leave a full-length part file beside the video's name."""
    out = str(tmp_path / "v.mp4")

    def writes_the_part(project, part, progress=None, **kw):
        with open(part, "wb") as f:
            f.write(b"frames")
        return part

    monkeypatch.setattr("gexocreator.video.render.render_video", writes_the_part)
    def refuses(src, dst, *a, **k):
        if str(dst).endswith(".mp4"):
            raise OSError(28, "No space left on device")
        return real_replace(src, dst, *a, **k)

    real_replace = os.replace
    monkeypatch.setattr(os, "replace", refuses)

    with pytest.raises(OSError):
        pipeline.stage_video(_project(), str(tmp_path))

    assert not os.path.exists(out), "a video exists at the deliverable path after a refused move"
    assert not [n for n in os.listdir(tmp_path) if ".part" in n], (
        f"a part file was left behind: {os.listdir(tmp_path)}")
