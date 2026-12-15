"""A video whose length could not be measured is not a video that fits.

manager.publish asks video_seconds() for the length and video_seconds returns 0.0 for anything ffprobe cannot
read - a corrupt header, a file being written, a machine without ffprobe. The length check is
`if seconds and seconds > plat.max_seconds`, so 0.0 passes it: the post goes out with no word that the app
never measured the one number it enforces, and the platform is the thing that answers. The user reads "the
post was not accepted" from a platform that never says how long his video was.

Zero seconds is unknown, not short. The app has to say so, and it has to keep posting: a machine where every
measurement fails is not a reason to refuse every video.
"""
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import manager


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")            # not a video: ffprobe reads no duration from it
    return Project(title="T", video_path=str(v), caption_text="a caption", aspect="9:16")


def test_a_post_says_when_it_could_not_measure_the_length(tmp_path, monkeypatch):
    from gexocreator.publish import direct
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"a": "b"})
    posted = []
    monkeypatch.setitem(direct.PUBLISHERS, "tiktok", lambda project, creds: posted.append(1) or "ok")
    r = manager.publish(_project(tmp_path), "tiktok", str(tmp_path / "o"))
    assert r["status"] == "posted", r
    kinds = [c.get("kind") for c in r.get("checks") or []]
    assert "length_unknown" in kinds, (
        f"the length was never measured and the result says nothing about it: {r.get('checks')}")


def test_the_pack_names_the_unmeasured_length_too(tmp_path):
    import json, os
    from gexocreator.publish import export
    p = _project(tmp_path)
    d = export.export_pack(p, "tiktok", str(tmp_path / "o"), seconds=0.0)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    said = " ".join(spec["warnings"]).lower()
    assert "length" in said or "duration" in said, said
    assert spec["length"]["checked"] is False, spec["length"]
