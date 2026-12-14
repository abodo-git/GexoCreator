"""A time that has already gone must not be scheduled as though it were still to come.

The queue fires anything that is due, so a time in the past is not a future post - it is a post now, or a
reminder to post now, under a date the person believes is still ahead. Measured 2026-12-14 at 1440: typing
2026-12-13 09:00 on 2026-12-14 and pressing Schedule was accepted and confirmed with
"Telegram channel: reminder to export and post by hand 2026-12-13 09:00". Nothing on the screen said the
time had gone.
"""
import datetime
import json
import os

from .harness import seed_project


def test_a_time_that_has_passed_is_refused_instead_of_scheduled(app_factory):
    past = (datetime.datetime.now() - datetime.timedelta(days=1)).strftime("%Y-%m-%d 09:00")

    def seed(home):
        return seed_project(home, title="Past project", with_video=True)

    a = app_factory(seed=seed, size={"width": 1440, "height": 900})
    a.click_label("Past project")
    a.page.wait_for_timeout(1500)
    field = next(n for n in a.nodes() if n["label"] == "Publish at" and n["w"] > 40)
    a.type_into(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2, past)
    a.page.wait_for_timeout(300)
    a.click_label("Schedule")
    a.page.wait_for_timeout(1500)

    texts = a.texts()
    # the whole sentence, not a fragment: tests/test_i18n_coverage.py reads the English strings the app can
    # reach and fails when one appears in no test, so a substring here would leave the sentence unguarded
    said = "That time has already passed - pick a time still to come."
    assert said in texts, (
        f"the app scheduled {past!r}, a time that has already gone, without saying so: {texts[:500]}")
    path = os.path.join(a.home, "schedule.json")
    queued = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    assert not queued, f"a time in the past was put on the queue and will fire at once: {queued}"
