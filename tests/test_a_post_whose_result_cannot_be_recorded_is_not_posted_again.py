"""A post whose result could not be written down must not be posted a second time.

run_due() publishes each due item and saves the whole queue once, at the end. If that save fails - a full disk,
a read-only home - the ticker swallows the exception, the file still says "pending", and the next tick sixty
seconds later publishes the same item again. The first post is public; the second is a duplicate under his name
that he never asked for.

The queue has to write ahead of the post: the row says it is being posted before the publisher is called, so a
result that cannot be written leaves the row saying "posting", not "pending" - and the next tick says the outcome
is unknown instead of posting it again.
"""
import datetime
import json

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import scheduler


def _project(tmp_path):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v)); pj = str(tmp_path / "p.json"); p.save(pj)
    return pj


def test_the_second_tick_does_not_post_again(tmp_path, monkeypatch):
    pj = _project(tmp_path)
    monkeypatch.setattr(scheduler.manager, "can_attempt", lambda pid: True)
    posted = []
    monkeypatch.setattr(scheduler.manager, "publish",
                        lambda *a, **k: posted.append(1) or {"status": "posted", "detail": "", "checks": []})
    now = datetime.datetime(2026, 1, 5, 12, 0)
    scheduler.add(pj, "tiktok", now - datetime.timedelta(minutes=1))

    real_save = scheduler._save
    state = {"fail_on": 2, "calls": 0}

    def flaky(items):
        # call 1 is the write-ahead (must succeed), call 2 is the result of the run (must fail)
        state["calls"] += 1
        if state["calls"] == state["fail_on"]:
            raise OSError(28, "No space left on device")
        return real_save(items)

    monkeypatch.setattr(scheduler, "_save", flaky)

    scheduler.run_due(str(tmp_path / "o"), now)          # posts, and cannot record it
    assert len(posted) == 1, posted

    state["fail_on"] = -1
    scheduler.run_due(str(tmp_path / "o"), now + datetime.timedelta(minutes=1))

    assert len(posted) == 1, f"the same post went out {len(posted)} times: the queue could not record the first"
    rows = json.load(open(scheduler._file(), encoding="utf-8"))
    assert rows and rows[0]["status"] != "pending", rows[0]


def test_the_uncertain_row_stays_on_the_screen_and_says_what_to_do():
    """The row the app cannot finish must be the one he sees: it is the only row whose answer is on the account,
    not in the app."""
    from gexocreator.core.i18n import t
    from gexocreator.ui.app import ticker_says
    assert ticker_says("uncertain") == "post_uncertain"
    assert t("en", "post_uncertain") == ("a scheduled post may or may not have gone out - the app could not "
                                         "record the result, so check the account")
    assert t("ar", "post_uncertain") == ("منشور مجدول قد يكون نُشر أو لم يُنشر - لم يستطع التطبيق تسجيل النتيجة، "
                                         "فراجع الحساب")
