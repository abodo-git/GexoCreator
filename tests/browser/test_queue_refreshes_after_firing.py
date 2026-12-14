"""When the queue fires an item, the screen has to stop offering to cancel it.

The row is built from the queue as it is at render time, and the ticker fired items without asking for a
new render. Measured 2026-12-14 at 1440 with GEXO_TICK_SECONDS=2: a due item was exported by the poller -
schedule.json said status "exported", happened "reminded" - and the screen still showed "Scheduled · 1"
with a live "Cancel the post for Promised project" on it. A cancel there answers "Canceled" for something
that already happened, and the person cannot tell whether his commitment was kept.
"""
import datetime
import json
import os

from .harness import seed_project


def test_the_queue_row_goes_when_the_item_fires(app_factory):
    def seed(home):
        p = seed_project(home, title="Promised project", with_video=True)
        when = (datetime.datetime.now() - datetime.timedelta(minutes=1)).isoformat(timespec="seconds")
        with open(os.path.join(home, "schedule.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "pr000001", "project": p, "platform": "telegram",
                        "title": "Promised project", "when": when, "status": "pending",
                        "result": "", "promised": "post", "happened": ""}], f)
        return p

    a = app_factory(seed=seed, size={"width": 1440, "height": 900},
                    env_extra={"GEXO_NO_TICKER": "", "GEXO_TICK_SECONDS": "2"})
    # the poller has fired it by now: the file says so, and the app said so
    fired = a.wait_until(lambda: json.load(open(os.path.join(a.home, "schedule.json"),
                                                encoding="utf-8"))[0]["status"] != "pending", 30)
    assert fired, "the poller never fired the due item, so this test measures nothing"
    a.page.wait_for_timeout(3000)
    texts = a.texts()
    assert "Cancel the post for Promised project" not in texts, (
        f"the screen still offers to cancel an item that has already fired: {texts[:600]}")
