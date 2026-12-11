"""A scheduled post records the zone it was promised in, and fires by the instant, not the wall clock.

The queue stored `when.isoformat()` from a naive datetime parsed out of the text the user typed, and run_due
compared it to `datetime.now()` - both naive local. So the item never said which zone it meant, and the
comparison only held while the machine's zone stayed put. Egypt moved back onto DST in 2023, so a post
scheduled across a shift fires an hour off, and the record cannot even be read afterwards to say which
promise was made.

Measured 2026-12-11 on the real path the Schedule button takes (strptime of "%Y-%m-%d %H:%M", then
scheduler.add): the stored "when" carried no offset at all.
"""
import datetime

from gexocreator.core import config
from gexocreator.publish import scheduler


def _schedule(tmp_path, text="2026-12-11 15:00"):
    """The path the button takes: the typed text, parsed the way the app parses it, then add()."""
    config.HOME = str(tmp_path / "h")
    when = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M")
    return scheduler.add("proj.json", "telegram", when, title="t")


def test_a_scheduled_time_records_the_zone_it_was_meant_in(tmp_path):
    it = _schedule(tmp_path)
    parsed = datetime.datetime.fromisoformat(it["when"])
    assert parsed.tzinfo is not None, (
        f"the queue stored a bare wall clock with no zone: {it['when']!r} - months later nothing can say "
        f"whether that was 15:00 Cairo or 15:00 somewhere else")


def test_a_post_due_at_an_instant_fires_at_that_instant_in_another_zone(tmp_path):
    """15:00 in the zone it was scheduled in is due the moment that instant passes, wherever the machine
    has moved to since."""
    it = _schedule(tmp_path)
    promised = datetime.datetime.fromisoformat(it["when"])
    later = promised + datetime.timedelta(minutes=1)
    done = scheduler.run_due(str(tmp_path / "out"), now=later)
    assert [d["id"] for d in done] == [it["id"]], (
        f"the item was not due one minute after the instant it was promised for; promised {promised!r}, "
        f"asked at {later!r}")
