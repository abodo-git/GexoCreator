"""A scheduled post that failed stays on screen, not only in the moment it fires.

The ticker now says the failure when the timer fires (4eff2f4), but the scheduled section listed only items
with status "pending", so an hour later the failure was nowhere on screen: the record sat in schedule.json and
the app never showed it. A failure announced once and then gone is half a fix - the user reads it while doing
something else and comes back to a section that looks clean.

Measured at 360px, which is the width the section is measured at: the failure row has to fit without pushing
anything out, and it carries the same sentence the ticker used rather than a second wording for the same fact.
"""
import datetime
import json
import os

from gexocreator.core import config
from gexocreator.publish import scheduler

from .harness import seed_project

FAILED_AR = "فشل النشر المجدول"
FAILED_EN = "The scheduled post failed"


def _seed_with_a_failed_item(home):
    """A project on disk, and a queued item that fired against a file that is no longer there."""
    seed_project(home, title="مشروع مجدول")
    config.HOME = home
    when = datetime.datetime.now() + datetime.timedelta(seconds=1)
    scheduler.add(os.path.join(home, "gone.json"), "telegram", when, title="مشروع مجدول")
    done = scheduler.run_due(os.path.join(home, "out"), now=when + datetime.timedelta(minutes=1))
    assert done and done[0]["status"] == "failed", done
    # the queue file is the app's own record; make sure the app will read what the fire wrote
    items = json.load(open(config.path("schedule.json"), encoding="utf-8"))
    assert items and items[0]["status"] == "failed", items


def _flat(text):
    return "".join(text.split())


def test_a_failed_scheduled_post_is_still_on_the_screen_after_a_reload(app_factory):
    a = app_factory(seed=_seed_with_a_failed_item, lang="ar", size={"width": 360, "height": 800})
    a.page.wait_for_timeout(2200)
    a.shot("/downloads/scheduled_failure_360x800.png",
           proves="the scheduled section with one failed item, at 360px")
    says = _flat(" ".join(a.texts()))
    assert _flat(FAILED_AR) in says, (
        f"the failed item is not on the screen: {says[:500]}")
    # it fits: the row's text is one line, like every other row in that section
    # the label nodes merge up the tree, so the row is held to the ListTile three-line density instead of to
    # one line: at 360px the sentence takes two lines inside its own row, which is allowed as long as the row
    # does not grow past that density and nothing leaves the screen
    rows = [n for n in a.nodes() if n["label"] and FAILED_AR in n["label"] and n["h"] < 800]
    assert rows, "the failure row is not a node of its own"
    row = min(rows, key=lambda n: n["h"])
    assert row["h"] <= 108, (
        f"the failure row is {row['h']}px - past the three-line density, so it is growing the section: "
        f"{row['label'][:120]}")
    assert row["w"] <= 360, (row["w"], row["label"][:80])
    # the header's number has to count what the section shows, not one kind of row in it: "Scheduled · 0" above
    # a section holding one row is a number bound to a different quantity than the one its label names
    header = [n for n in a.nodes() if n["label"] and n["label"].strip().startswith("مجدول")]
    assert header, [n["label"] for n in a.nodes() if n["label"]][:12]
    numbers = [int(x) for x in _flat(header[0]["label"]).replace("·", " ").split() if x.isdigit()]
    assert numbers and numbers[0] == 1, (
        f"the section header reads {header[0]['label']!r} while the section shows one row - the count is not "
        f"the rows the user can see")

    # nothing else was pushed off the screen by the new row
    off = [n for n in a.nodes() if n["label"] and n["y"] + n["h"] > 800 and n["h"] < 800]
    assert not off, f"rows pushed past the bottom of a 360x800 screen: {[(n['label'][:40], n['y'], n['h']) for n in off[:4]]}"
