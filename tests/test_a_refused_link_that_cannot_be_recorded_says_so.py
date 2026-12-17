"""A refusal the app cannot write down must still reach the person who will try again.

When the platform refuses the credentials, publish() calls mark_rejected(pid) inside a bare `except OSError:
pass`. mark_rejected writes the settings file, so on a read-only home or a full disk that write fails, the
refusal is forgotten, and the row keeps saying "Linked" about credentials the platform just refused. The app
has the fact and throws it away: the next attempt takes the same route, is refused the same way, and quietly
turns his post into a pack with a reminder - twice - with nothing on screen saying why.
"""
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import direct, manager


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption", aspect="9:16")


def test_the_refusal_is_named_when_it_cannot_be_written_down(tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)

    def refuse(project, creds):
        # the transport raises a typed refusal for a 401; a bare RuntimeError whose message says 401 is not
        # one any more (see test_a_rejected_token_is_not_a_link.py), so this test has to raise the type
        from gexocreator.publish import http
        raise http.AuthError("HTTP 401: Unauthorized", code=401)

    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", refuse)

    def boom(_pid):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(manager, "mark_rejected", boom)

    r = manager.publish(_project(tmp_path), "tiktok", str(tmp_path / "o"))

    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "link_unrecorded" in kinds, (
        f"the account refused the post and the app could not record that, and nothing says so: {r.get('checks')}")
