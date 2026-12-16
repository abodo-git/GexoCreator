"""A re-export with no current video must not leave the previous export's video in the pack.

The pack folder is per platform and reused: exporting "telegram" twice writes into the same
out/telegram. export_pack copies the video only when the project's file exists, and writes caption.txt and
spec.json either way. So after the video goes missing (deleted, moved, a variant cleaned up), a re-export
leaves the OLD video.mp4 and cover.png sitting in the folder next to a NEW caption and a NEW spec - a pack
that reads as one project and would post another's video. Worse than a missing pack: the old test in
test_pack_missing_video.py cannot see it, because a video.mp4 *is* there.

The pack must not contain a video that is not the one this export is about.
"""
import os

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import manager


def test_a_reexport_with_no_video_does_not_leave_the_previous_video_in_the_pack(tmp_path):
    config.HOME = str(tmp_path / "h")
    out = tmp_path / "out"
    d = out / "telegram"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"yesterday's video")
    (d / "cover.png").write_bytes(b"yesterday's cover")

    p = Project(title="T", video_path=str(tmp_path / "gone.mp4"), caption_text="today's caption")
    r = manager.publish(p, "telegram", str(out))

    assert not os.path.exists(d / "video.mp4"), (
        "the pack kept the previous export's video next to this export's caption - "
        "posting it posts the wrong video")
    assert not os.path.exists(d / "cover.png"), "the pack kept the previous export's cover"
    said = [c for c in r.get("checks") or [] if c.get("kind") == "video"]
    assert said, f"the pack has no video and nothing says so: checks={r.get('checks')}"


def test_a_stale_file_that_cannot_be_removed_is_named_in_the_spec(tmp_path, monkeypatch):
    """When the previous video cannot be deleted (read-only folder, another program holding it) the pack
    still has to hand the user a warning they can act on - a silent chimera is the defect."""
    import json

    from gexocreator.publish import export as export_mod

    config.HOME = str(tmp_path / "h")
    out = tmp_path / "out"
    d = out / "telegram"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"yesterday's video")

    real_remove = export_mod.os.remove

    def refuses(path, *a, **k):
        if str(path).endswith("video.mp4"):
            raise PermissionError(13, "Permission denied")
        return real_remove(path, *a, **k)

    monkeypatch.setattr(export_mod.os, "remove", refuses)
    p = Project(title="T", video_path=str(tmp_path / "gone.mp4"), caption_text="today's caption")
    r = manager.publish(p, "telegram", str(out))

    assert r["status"] == "exported", r
    spec = json.loads((d / "spec.json").read_text())
    said = [w for w in spec["warnings"] if "previous export" in w]
    assert said, f"the spec does not say the folder holds a previous export's video: {spec['warnings']}"
    assert os.path.exists(d / "video.mp4"), "the test needs the stale file to survive"
