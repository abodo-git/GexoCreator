"""A cover that could not be made must not leave the previous video's cover in its place.

`_cover` swallows any failure on purpose - a cover must not cost the person their video. But the cover file
lives beside the video under a name built from the video's path, so when the video is re-rendered and the
cover render fails (a missing font, a locked file, a bad frame), the OLD cover stays exactly where the pack
looks for it. export_pack copies any cover that exists, so the pack carries a thumbnail with the previous
video's words on it, and nothing on screen says the cover is old.

The failure is fine; the wrong picture is not. A cover that cannot be made leaves no cover, which the pack
already reports in words ("the pack has no cover image").
"""
import os

from gexocreator.core import pipeline
from gexocreator.core.project import Project, Scene
from gexocreator.publish import manager
from gexocreator.video.cover import cover_path


def _project(tmp_path):
    v = tmp_path / "Sleep-tips.mp4"
    v.write_bytes(b"not really an mp4, but the pack only checks that it is there")
    p = Project(title="Sleep tips", video_path=str(v), caption_text="a caption", stage="video")
    p.scenes = [Scene(title="S1", narration="one line", duration=3.0)]
    return p


def test_a_cover_that_cannot_be_made_leaves_no_cover(tmp_path, monkeypatch):
    p = _project(tmp_path)
    stale = cover_path(p.video_path)
    with open(stale, "wb") as f:
        f.write(b"the previous video's cover")

    def refuses(project, out_png, aspect=""):
        raise RuntimeError("no font for the title")

    monkeypatch.setattr("gexocreator.video.cover.render_cover", refuses)
    pipeline._cover(p, p.video_path)

    assert not os.path.exists(stale), (
        "the previous video's cover is still beside the new video, and the pack will copy it")


def test_the_pack_does_not_ship_the_previous_videos_cover(tmp_path, monkeypatch):
    p = _project(tmp_path)
    stale = cover_path(p.video_path)
    with open(stale, "wb") as f:
        f.write(b"the previous video's cover")
    monkeypatch.setattr("gexocreator.video.cover.render_cover",
                        lambda project, out_png, aspect="": (_ for _ in ()).throw(RuntimeError("no font")))
    pipeline._cover(p, p.video_path)

    out = tmp_path / "out"
    manager.publish(p, "telegram", str(out))
    pack_cover = out / "telegram" / "cover.png"
    assert not pack_cover.exists() or pack_cover.read_bytes() != b"the previous video's cover", (
        "the pack shipped the previous video's cover as this video's thumbnail")
