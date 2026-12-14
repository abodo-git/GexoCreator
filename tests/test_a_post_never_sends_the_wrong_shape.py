"""A direct post never sends a video the platform cannot show, and says which shape it has instead.

The loss: his project is 16:9. He links TikTok, whose only shape is 9:16, and taps the row's Direct publish.
The app posts the landscape file to a vertical platform - in public, under his name - and says nothing. The
app already knew: `spec_checks` names the aspect mismatch and the export line has a sentence for it. The
direct path simply never asked.

The line it must say is the one that already exists: the aspect check travels back with the result and the
export line words it. Nothing here invents a new sentence for the user.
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


def _project(tmp_path, aspect):
    manager, platforms, direct, Project = modules()
    p = Project(id="p1", aspect=aspect, lang="en", title="t")
    d = tmp_path / "proj"
    d.mkdir(parents=True, exist_ok=True)
    vid = d / "video.mp4"
    vid.write_bytes(b"\x00" * 2048)
    p.video_path = str(vid)
    return p


def test_a_landscape_video_is_not_posted_to_a_vertical_platform(tmp_path, monkeypatch):
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: posted.append(1) or "ok")
    r = manager.publish(_project(tmp_path, "16:9"), "tiktok", str(tmp_path / "out"))
    assert not posted, "a 16:9 file was sent to a platform whose only shape is 9:16"
    assert r["status"] == "exported", r
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "aspect" in kinds, f"the result has to carry the shape it refused to post: {r.get('checks')}"


def test_a_matching_video_still_posts(tmp_path, monkeypatch):
    """The guard must not stop the ordinary case: a 9:16 project goes to a 9:16 platform."""
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home2"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: posted.append(1) or "ok")
    r = manager.publish(_project(tmp_path, "9:16"), "tiktok", str(tmp_path / "out2"))
    assert posted, "a video in the platform's own shape must still post"
    assert r["status"] == "posted"


def test_a_rendered_variant_is_what_gets_posted(tmp_path, monkeypatch):
    """The other direction: a variant at the right shape is used, so the guard does not block a good post."""
    manager, platforms, direct, Project = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home3"))
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    p = _project(tmp_path, "16:9")
    var = tmp_path / "proj" / "video_9x16.mp4"
    var.write_bytes(b"\x00" * 2048)
    p.variants = {"9:16": str(var)}
    seen = {}
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok",
                        lambda project, creds: seen.setdefault("path", project.video_path) or "ok")
    r = manager.publish(p, "tiktok", str(tmp_path / "out3"))
    assert r["status"] == "posted", r
    assert os.path.basename(seen["path"]) == "video_9x16.mp4", seen
