"""A scheduled post that failed must not be reported as "Done".

The record of a promise, on the last path that still lied about it. scheduler.run_due marks an item
"failed" with the reason when the work cannot happen - the project file was moved or deleted, the render
raised, the platform rejected it - and the queue keeps that record. The app then says one of three sentences
when the timer fires, and "failed" was not one of them: ticker_says fell through to "done", so a post that
never happened was announced with the word for a post that did.

Measured on the real path: an item scheduled against a project file that is no longer on disk, fired by
run_due, comes back {"status": "failed", "happened": "failed"} - and the app said "Done".
"""
import datetime

from gexocreator.core import config
from gexocreator.publish import scheduler
from gexocreator.ui.app import ticker_says


def _fired_missing_project(tmp_path):
    config.HOME = str(tmp_path / "h")
    when = datetime.datetime.now() + datetime.timedelta(seconds=1)
    scheduler.add(str(tmp_path / "gone.json"), "telegram", when, title="مشروع محذوف")
    done = scheduler.run_due(str(tmp_path / "out"), now=when + datetime.timedelta(minutes=1))
    assert done and done[0]["happened"] == "failed", done
    return done[0]


def test_a_scheduled_post_that_failed_is_not_announced_as_done(tmp_path):
    it = _fired_missing_project(tmp_path)
    said = ticker_says(it["happened"])
    assert said != "done", (
        f"the queue recorded {it['happened']!r} with the reason {it['result']!r}, and the app told the user "
        f"{said!r} - a post that never happened, announced with the word for one that did")


def test_the_failure_sentence_exists_in_both_languages():
    """The sentence the ticker picks has to be a sentence, in both languages, and not the key itself."""
    from gexocreator.core.i18n import t
    en, ar = t("en", "schedule_failed"), t("ar", "schedule_failed")
    assert en == "The scheduled post failed - open the project to see why", en
    assert ar and ar != "schedule_failed", ar
    assert en != ar, "the Arabic sentence is missing and fell back to the English one"
