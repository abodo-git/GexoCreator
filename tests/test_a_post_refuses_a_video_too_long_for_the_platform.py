"""A post does not send a video longer than the platform allows.

The loss: he renders three minutes and posts to X, whose limit the registry already holds at 140 seconds. The
platform rejects it, the app says "the post was not accepted", and he learns nothing he could not have been
told before the request - the number was in `Platform.max_seconds` the whole time. On a platform that
truncates instead of rejecting, worse: the post goes out with the end missing.

The number is not invented here. It is the registry's own conservative published value, and the same one the
export line has always quoted back to him.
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


def _project(tmp_path, aspect="16:9"):
    manager, platforms, direct, Project = modules()
    p = Project(id="p1", aspect=aspect, lang="en", title="t")
    d = tmp_path / "proj"
    d.mkdir(parents=True, exist_ok=True)
    vid = d / "video.mp4"
    vid.write_bytes(b"\x00" * 2048)
    p.video_path = str(vid)
    return p


def test_a_video_over_the_platforms_limit_is_not_posted(tmp_path, monkeypatch):
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "h1"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 200.0)      # X allows 140
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "x", lambda project, creds: posted.append(1) or "ok")
    r = manager.publish(_project(tmp_path), "x", str(tmp_path / "o1"))
    assert not posted, "a 200s video was sent to a platform whose limit is 140s"
    assert r["status"] == "exported", r
    checks = r.get("checks") or []
    assert any(c.get("kind") == "length" and c.get("max") == 140 for c in checks), checks


def test_a_video_inside_the_limit_still_posts(tmp_path, monkeypatch):
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "h2"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    monkeypatch.setattr(manager, "video_seconds", lambda path: 30.0)
    monkeypatch.setitem(direct.PUBLISHERS, "x", lambda project, creds: "posted-ok")
    r = manager.publish(_project(tmp_path), "x", str(tmp_path / "o2"))
    assert r["status"] == "posted", r
    assert not (r.get("checks") or []), r.get("checks")


def test_the_sentence_exists_in_both_languages():
    from gexocreator.core import i18n
    assert "{seconds}" in i18n.STRINGS["en"]["warn_length"] and "{max}" in i18n.STRINGS["en"]["warn_length"]
    assert "{seconds}" in i18n.STRINGS["ar"]["warn_length"] and "{max}" in i18n.STRINGS["ar"]["warn_length"]
