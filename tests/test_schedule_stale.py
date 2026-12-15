import datetime
from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import scheduler


def _project(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v)); pj = str(tmp_path / "p.json"); p.save(pj)
    return pj


def _recorder(monkeypatch):
    calls = []

    def fake_publish(*a, **k):
        calls.append(a)
        return {"status": "posted", "detail": "", "checks": []}

    monkeypatch.setattr(scheduler.manager, "can_attempt", lambda pid: True)
    monkeypatch.setattr(scheduler.manager, "publish", fake_publish)
    return calls


def test_an_item_due_three_days_ago_is_not_posted_when_the_app_opens(tmp_path, monkeypatch):
    """He schedules a post for Monday 9am and closes the laptop. He opens the app on Thursday: the queue
    posted Monday's item to a live audience, at a time nobody chose, with no question asked. The row he is
    looking at says it was due Monday."""
    config.HOME = str(tmp_path / "h")
    calls = _recorder(monkeypatch)
    pj = _project(tmp_path)
    now = datetime.datetime(2026, 1, 5, 12, 0)
    it = scheduler.add(pj, "tiktok", now - datetime.timedelta(days=3))
    done = scheduler.run_due(str(tmp_path / "o"), now)
    assert calls == [], "a post due three days ago went out the moment the app opened"
    assert (done[0]["status"], done[0]["happened"]) == ("missed", "missed"), done[0]
    assert "3" in done[0]["result"] and "day" in done[0]["result"], done[0]["result"]
    assert [i["status"] for i in scheduler.load()] == ["missed"]
    assert scheduler.run_due(str(tmp_path / "o"), now) == [], "a missed item is not re-run on the next poll"


def test_an_item_a_few_hours_late_still_goes_out(tmp_path, monkeypatch):
    """The ordinary case is a closed laptop overnight, not a three-day gap. Being a couple of hours late is
    what he would have wanted; being told it was missed is not."""
    config.HOME = str(tmp_path / "h")
    calls = _recorder(monkeypatch)
    pj = _project(tmp_path)
    now = datetime.datetime(2026, 1, 5, 12, 0)
    it = scheduler.add(pj, "tiktok", now - datetime.timedelta(hours=2))
    done = scheduler.run_due(str(tmp_path / "o"), now)
    assert len(calls) == 1, "a post two hours late was dropped"
    assert (done[0]["status"], done[0]["happened"]) == ("posted", "posted"), done[0]


def test_a_missed_item_says_so_in_the_words_the_user_reads():
    from gexocreator.ui.app import ticker_says
    from gexocreator.core.i18n import t
    key = ticker_says("missed")
    assert key == "post_missed"
    # the sentence itself, in both languages: the ticker used to say "Done" for a post that never went out,
    # and "Done" is the one word the user cannot check
    assert t("en", key) == "Too late to post - not posted"
    assert t("ar", key) == "فات موعده - لم يُنشر"
