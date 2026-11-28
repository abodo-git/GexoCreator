import datetime
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import scheduler


def test_due_items_run_once(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v)); pj = str(tmp_path / "p.json"); p.save(pj)
    now = datetime.datetime(2026, 1, 1, 12, 0)
    a = scheduler.add(pj, "tiktok", now - datetime.timedelta(minutes=5))
    b = scheduler.add(pj, "x", now + datetime.timedelta(hours=1))
    done = scheduler.run_due(str(tmp_path / "o"), now)
    assert [d["id"] for d in done] == [a["id"]] and done[0]["status"] == "exported"
    assert scheduler.run_due(str(tmp_path / "o"), now) == []
    assert [i["status"] for i in scheduler.load()] == ["exported", "pending"]
    scheduler.remove(b["id"]); assert len(scheduler.load()) == 1


def test_missing_project_marks_failed(tmp_path):
    config.HOME = str(tmp_path / "h")
    scheduler.add(str(tmp_path / "nope.json"), "x", datetime.datetime(2020, 1, 1))
    assert scheduler.run_due(str(tmp_path / "o"))[0]["status"] == "failed"
