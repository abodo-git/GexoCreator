"""A reminder file that cannot be written must not turn a finished pack into a failure.

manager.publish builds the pack and then calls save_reminder(), which writes reminder.ics into the pack folder
with no guard at all. A read-only folder, a full disk or a permissions change on that one file raises OSError out
of publish, and the caller records the whole item as failed - while the pack (video, cover, caption, spec) is
sitting in the folder, finished. The person is told the post failed and has no idea the thing he needed was
produced; the queue row says "failed" and the reminder was the only part that did not work.

The reminder is a convenience. The pack is the work.
"""
import os

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import export, manager


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption", aspect="9:16")


def _break_reminder(monkeypatch):
    real = export.atomic.write_text

    def write_text(path, *a, **k):
        if str(path).endswith("reminder.ics"):
            raise OSError(13, "Permission denied", path)
        return real(path, *a, **k)

    monkeypatch.setattr(export.atomic, "write_text", write_text)


def test_the_pack_is_still_reported_and_the_reminder_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "creds_for", lambda pid: None)
    _break_reminder(monkeypatch)
    r = manager.publish(_project(tmp_path), "telegram", str(tmp_path / "o"))
    assert r["status"] == "exported", r
    assert os.path.exists(os.path.join(r["detail"], "spec.json")), r["detail"]
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "reminder" in kinds, f"the reminder was not written and nothing says so: {r.get('checks')}"
    assert r.get("reminder") in (None, ""), r.get("reminder")
