"""A schedule the app could not save must not look saved.

The Schedule button calls scheduler.add(), which writes schedule.json, and then shows a confirmation naming the
platform and the time. Nothing catches a failure to write: a read-only home, a full disk or a permissions change
raises out of the click handler, the confirmation never appears, and the screen shows nothing at all. He pressed
Schedule and the app did not say whether the post is going out - the worst answer of the three, because he will
either assume it is queued or press again and end up with two posts.

Nothing is queued either way; the app has to say that.
"""
import pytest

from tests.test_ui import button, click, field, make_project, page, snack_text  # noqa: F401
from gexocreator.publish import scheduler


def test_a_queue_that_cannot_be_written_is_said_out_loud(page, monkeypatch):
    make_project(page, monkeypatch)
    field(page, "Publish at").value = "2030-01-02 09:30"

    def boom(_items):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(scheduler, "_save", boom)

    click(page, button(page, "Schedule"))     # must not raise out of the handler

    assert scheduler.load() == [], "a row was queued in memory although it could not be written"
    said = snack_text(page)
    assert "could not be written" in said.lower(), said


def test_the_sentence_says_nothing_was_scheduled():
    from gexocreator.core.i18n import t
    assert t("en", "schedule_not_saved") == ("the queue could not be written, so nothing was scheduled")
    assert t("ar", "schedule_not_saved") == ("تعذّر حفظ الطابور، فلم يُجدول شيء")
