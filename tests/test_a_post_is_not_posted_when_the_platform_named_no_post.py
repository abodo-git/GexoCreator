"""A call that came back 200 with no post in it is not a post.

`manager.publish` says "posted" whenever the publisher returns without raising, and two publishers return
whatever the answer happened to carry: mastodon returns `s.get("url") or s.get("id")` and wordpress returns
`p.get("link")`. When the answer names no post - an empty body, a maintenance page served with 200, a
compatible server that reports its own refusal inside a 200 - both return None, publish returns
`{"status": "posted", "detail": None}`, and the pack is never made.

The person reads Posted on the row. Nothing was posted and there is no pack in his folder, so there is nothing
to post by hand either. He finds out from the account, or he does not find out.

The honest answer is the same one a publisher that raises gets: "uncertain" - the app cannot tell - with the
pack still made, because the work has to survive whatever happened.
"""
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import direct, manager


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption", aspect="9:16")


def _creds(pid, **fields):
    return fields


def test_mastodon_naming_no_post_is_not_a_post(tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"instance_url": "https://m.example", "access_token": "t"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)
    monkeypatch.setattr(manager, "spec_checks", lambda *a, **k: [])

    def answer(method, url, headers=None, data=None, timeout=300):
        if url.endswith("/api/v2/media"):
            return 200, {"id": "media-1"}
        # the status call answers 200 and names no post
        return 200, {"error": "this instance refused the status"}

    monkeypatch.setattr(direct.http, "request", answer)
    made = []
    monkeypatch.setattr(manager, "export_pack", lambda project, pid, out, seconds: made.append(pid) or str(tmp_path / "pack"))

    r = manager.publish(_project(tmp_path), "mastodon", str(tmp_path / "o"))

    assert r["status"] != "posted", f"a call that named no post was reported as a post: {r}"
    assert r["status"] == "uncertain", f"the app cannot tell whether it landed, and said {r['status']}: {r}"
    assert made, "no pack was made, so there is nothing for him to post by hand"
    assert r.get("pack"), f"the pack is not in the result: {r}"
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "post_uncertain" in kinds, f"nothing tells the screen why the row is uncertain: {r.get('checks')}"


def test_wordpress_naming_no_link_is_not_a_post(tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"site_url": "https://w.example", "username": "u", "app_password": "p"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)
    monkeypatch.setattr(manager, "spec_checks", lambda *a, **k: [])

    def answer(method, url, headers=None, data=None, timeout=300):
        if url.endswith("/media"):
            return 201, {"id": 7, "source_url": "https://w.example/v.mp4"}
        # the post call answers 200 with a body that is not a post
        return 200, {"code": "rest_cannot_create", "message": "Sorry, you are not allowed to create posts."}

    monkeypatch.setattr(direct.http, "request", answer)
    made = []
    monkeypatch.setattr(manager, "export_pack", lambda project, pid, out, seconds: made.append(pid) or str(tmp_path / "pack"))

    r = manager.publish(_project(tmp_path), "wordpress", str(tmp_path / "o"))

    assert r["status"] != "posted", f"a call that named no post was reported as a post: {r}"
    assert r["status"] == "uncertain", f"the app cannot tell whether it landed, and said {r['status']}: {r}"
    assert made, "no pack was made, so there is nothing for him to post by hand"


def test_a_publisher_that_names_nothing_is_not_a_post(tmp_path, monkeypatch):
    """The decision lives in publish(), so publish() must not trust a bare return either: an adapter that
    forgets to return the post's name would otherwise skip the pack and say Posted."""
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"token": "t"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)
    monkeypatch.setattr(manager, "spec_checks", lambda *a, **k: [])
    monkeypatch.setitem(manager.PUBLISHERS, "telegram", lambda project, creds: None)
    made = []
    monkeypatch.setattr(manager, "export_pack", lambda project, pid, out, seconds: made.append(pid) or str(tmp_path / "pack"))

    r = manager.publish(_project(tmp_path), "telegram", str(tmp_path / "o"))

    assert r["status"] != "posted", f"a publisher that named no post was reported as a post: {r}"
    assert r["status"] == "uncertain", f"said {r['status']}: {r}"
    assert made, "no pack was made"
