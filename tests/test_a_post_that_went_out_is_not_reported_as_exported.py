"""A post that went out stays "posted", even when the app cannot write down that it worked.

mark_verified() sits inside the try that wraps the publisher, and it writes the settings file. When that write
fails - a read-only home, a full disk - the exception is caught by the same handler that means "the platform
refused", the direct route is abandoned, a pack is exported, and publish returns "exported": the app tells him
the post was not made and to post it by hand. The post is public. He posts a second time.

A bookkeeping failure is not a failed post. The post's own status has to survive it, and the part that failed -
the record that this account works - has to be named.
"""
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import direct, manager


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption", aspect="9:16")


def test_the_status_survives_an_unwritable_settings_file(tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: posted.append(1) or "posted-ok")

    def boom(_st):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(config, "save_settings", boom)

    r = manager.publish(_project(tmp_path), "tiktok", str(tmp_path / "o"))

    assert posted, "the publisher was never called"
    assert r["status"] == "posted", f"a post that went out was reported as {r['status']}: {r}"
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "verify_unrecorded" in kinds, f"nothing says the verification record could not be written: {r.get('checks')}"
