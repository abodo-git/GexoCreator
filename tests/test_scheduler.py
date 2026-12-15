import datetime
import os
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
    # due a minute ago, not in 2020: the subject here is a project file that is gone, and since 2026-12-15 an
    # item hours past its time is recorded as missed before anything is loaded, which would test the other rule
    config.HOME = str(tmp_path / "h")
    now = datetime.datetime(2026, 1, 1, 12, 0)
    scheduler.add(str(tmp_path / "nope.json"), "x", now - datetime.timedelta(minutes=1))
    assert scheduler.run_due(str(tmp_path / "o"), now)[0]["status"] == "failed"


def _project(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v)); pj = str(tmp_path / "p.json"); p.save(pj)
    return pj


def test_an_unlinked_platform_is_promised_a_reminder_and_gets_one(tmp_path, monkeypatch):
    """No account on the platform, so there is no post to promise. The app exports the pack and the record
    says so - "Scheduled" there promised something it was never going to do."""
    config.HOME = str(tmp_path / "h")
    pj = _project(tmp_path)
    monkeypatch.setattr(scheduler.manager, "is_linked", lambda pid: False)
    now = datetime.datetime(2026, 1, 1, 12, 0)
    it = scheduler.add(pj, "tiktok", now)
    assert it["promised"] == "remind", it
    done = scheduler.run_due(str(tmp_path / "o"), now)
    assert (done[0]["promised"], done[0]["happened"]) == ("remind", "reminded"), done[0]
    assert done[0]["status"] == "exported"


def test_the_due_time_decides_from_the_account_then_not_from_the_promise(tmp_path, monkeypatch):
    """Both directions, because either one alone is a lie. An account linked between scheduling and the due
    time must not leave the app telling him to post by hand after it posted; an account removed must not
    leave it claiming a post. The promise stays as it was made, next to what actually happened."""
    config.HOME = str(tmp_path / "h")
    pj = _project(tmp_path)
    linked = {"now": False}
    # the promise follows whether a post will be ATTEMPTED (credentials in place), not whether the token was
    # verified: an unverified token is still tried. 2026-12-14, when the two questions were separated.
    monkeypatch.setattr(scheduler.manager, "can_attempt", lambda pid: linked["now"])
    monkeypatch.setattr(scheduler.manager, "publish",
                        lambda p, pid, out: {"status": "posted" if linked["now"] else "exported", "detail": "d"})
    now = datetime.datetime(2026, 1, 1, 12, 0)
    a = scheduler.add(pj, "tiktok", now)
    assert a["promised"] == "remind"
    linked["now"] = True
    got = {d["id"]: d for d in scheduler.run_due(str(tmp_path / "o"), now)}[a["id"]]
    assert (got["promised"], got["happened"]) == ("remind", "posted"), got
    b = scheduler.add(pj, "tiktok", now)
    assert b["promised"] == "post", b
    linked["now"] = False
    got = {d["id"]: d for d in scheduler.run_due(str(tmp_path / "o"), now)}[b["id"]]
    assert (got["promised"], got["happened"]) == ("post", "reminded"), got


def test_the_item_keeps_the_title_it_was_scheduled_with(tmp_path):
    """The queue row shows what he scheduled, not a file name: the project file can be moved or deleted
    before the time comes, and the fallback is the slug the file is named with."""
    config.HOME = str(tmp_path / "h")
    pj = _project(tmp_path)
    it = scheduler.add(pj, "tiktok", datetime.datetime(2026, 1, 1, 12, 0), title="Words project,")
    assert it["title"] == "Words project,"
    os.replace(pj, str(tmp_path / "moved.json"))
    assert scheduler.load()[0]["title"] == "Words project,", "the row would fall back to a file name"
