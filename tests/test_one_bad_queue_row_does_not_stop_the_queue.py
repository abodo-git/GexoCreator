"""One unreadable row in the queue must not stop every other post in it.

scheduler.load() returns whatever is in schedule.json, and run_due() reads each row's "when" before it looks at
anything else: `_aware(datetime.datetime.fromisoformat(it["when"]))`. A row whose time cannot be parsed - a hand
edit, a half-written file, an older format - raises ValueError out of run_due entirely. Nothing else in the queue
runs, nothing is recorded, and the app's ticker swallows it (`except Exception: pass`), so the row on screen still
says "Scheduled" with a time that has passed, every minute, forever, with no word about why.

The person's loss: the app is open, his post is due, nothing happens, and nothing tells him which row is
stopping it.
"""
import datetime
import json

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import scheduler


def _project(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v)); pj = str(tmp_path / "p.json"); p.save(pj)
    return pj


def test_a_row_with_an_unreadable_time_is_recorded_and_the_others_still_run(tmp_path, monkeypatch):
    config.HOME = str(tmp_path / "h")
    monkeypatch.setattr(scheduler.manager, "can_attempt", lambda pid: True)
    posted = []
    monkeypatch.setattr(scheduler.manager, "publish",
                        lambda *a, **k: posted.append(1) or {"status": "posted", "detail": "", "checks": []})
    pj = _project(tmp_path)
    now = datetime.datetime(2026, 1, 5, 12, 0)
    good = scheduler.add(pj, "tiktok", now - datetime.timedelta(minutes=1))
    items = scheduler.load()
    bad = dict(good, id="badrow1", when="not-a-time")
    items.append(bad)
    json.dump(items, open(scheduler._file(), "w", encoding="utf-8"), indent=2)

    done = scheduler.run_due(str(tmp_path / "o"), now)      # must not raise

    assert posted, "one unreadable row stopped the post that was due"
    by_id = {i["id"]: i for i in scheduler.load()}
    assert by_id[good["id"]]["status"] == "posted", by_id[good["id"]]
    assert by_id["badrow1"]["status"] == "failed", by_id["badrow1"]
    assert "time" in by_id["badrow1"]["result"].lower(), by_id["badrow1"]["result"]
    assert by_id["badrow1"]["happened"] == "failed"
    assert [d["id"] for d in done] and len(done) == 2
