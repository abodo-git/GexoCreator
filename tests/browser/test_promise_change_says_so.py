"""When the promise changes, the row has to say it changed.

He pressed Schedule while the account was linked, so the app recorded a post as what he asked for. By the
time it comes due the account is gone, and what will really happen is a reminder to post by hand. The row
says «reminder», which is honest about the future and silent about the change: he promised a post, it
quietly became something smaller, and the screen never told him.

Seeded from the broken state on purpose: an entry that promised a post, on a platform with no account, with
the time still ahead. A test written from the fixed screen would pass on a row that never mentioned it.
"""
import datetime
import json
import os

from .harness import seed_project


def test_a_promised_post_that_became_a_reminder_says_so(app_factory):
    def seed(home):
        p = seed_project(home, title="Promised project", with_video=True)
        when = (datetime.datetime.now() + datetime.timedelta(hours=3)).isoformat(timespec="seconds")
        with open(os.path.join(home, "schedule.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "pr000002", "project": p, "platform": "telegram",
                        "title": "Promised project", "when": when, "status": "pending",
                        "result": "", "promised": "post", "happened": ""}], f)
        return p

    a = app_factory(seed=seed, size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(2000)
    texts = a.texts()
    shot = a.shot("/downloads/promise_changed_1440.png",
                  proves="a queue row whose promised post became a reminder")
    said = ("You scheduled this as a post. The account is not linked now, so it will remind you to post by "
            "hand instead - link it on Publish to keep it a post.")
    assert said in texts, (
        f"the row says what will happen now but not that the promise changed: {texts[:700]}; frame {shot}")
