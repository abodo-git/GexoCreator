"""A post never sends a file that is not there, and never shortens his words without telling him.

Two lines off the constraint list of 2026-12-15, and both are the same shape as the wrong-shape post: the app
knows the fact and the post does not ask it.

1. The video path can be gone - deleted, moved, on a drive that is not mounted. `spec_checks` names it, the
   export path refuses to promise a post, and the direct path sends the path anyway: the platform answers with
   its own error, or worse, a post with no video goes out on a platform that allows text.
2. A caption longer than the platform allows is cut by `caption_fit` before it is sent. The cutting is honest -
   it is what the platform would do anyway - but a direct post returns no checks, so the man is never told that
   the sentence he wrote is not the sentence that was published, and hashtags are dropped the same way.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def modules():
    import sys
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from gexocreator.publish import manager, platforms, direct
    from gexocreator.core.project import Project
    return manager, platforms, direct, Project


def _project(tmp_path, aspect="9:16", caption="", tags=(), video=True):
    manager, platforms, direct, Project = modules()
    p = Project(id="p1", aspect=aspect, lang="en", title="t", caption_text=caption, hashtags=list(tags))
    d = tmp_path / "proj"
    d.mkdir(parents=True, exist_ok=True)
    vid = d / "video.mp4"
    if video:
        vid.write_bytes(b"\x00" * 2048)
    p.video_path = str(vid)
    return p


def test_a_missing_video_is_not_posted(tmp_path, monkeypatch):
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "h1"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: posted.append(1) or "ok")
    r = manager.publish(_project(tmp_path, video=False), "tiktok", str(tmp_path / "o1"))
    assert not posted, "a post went out pointing at a file that is not on disk"
    assert r["status"] == "exported", r
    assert any(c.get("kind") == "video" for c in r.get("checks") or []), r.get("checks")


def test_a_cut_caption_is_reported_with_the_post_that_cut_it(tmp_path, monkeypatch):
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "h2"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setitem(direct.PUBLISHERS, "x", lambda project, creds: "posted-ok")
    long_caption = "word " * 200          # far past X's 280
    r = manager.publish(_project(tmp_path, aspect="16:9", caption=long_caption), "x", str(tmp_path / "o2"))
    assert r["status"] == "posted", r
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "caption" in kinds or "tags" in kinds, (
        f"the post cut his words and the result carries nothing that says so: {r}")


def test_a_post_that_fits_says_nothing_extra(tmp_path, monkeypatch):
    """The guard must not turn every ordinary post into a warning."""
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "h3"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: "posted-ok")
    # a measured length that fits: the fixture's video is two kilobytes of zeroes, so ffprobe reads nothing
    # from it and an unmeasured length is reported since 2026-12-15 - which is a different test
    monkeypatch.setattr(manager, "video_seconds", lambda path: 12.0)
    r = manager.publish(_project(tmp_path, caption="short and fine"), "tiktok", str(tmp_path / "o3"))
    assert r["status"] == "posted", r
    assert not (r.get("checks") or []), r.get("checks")

