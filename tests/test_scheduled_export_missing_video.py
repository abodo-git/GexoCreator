"""A scheduled export that has nothing to post says so, instead of telling him to go and post it.

The 2026-12-11 fix (42ed4e9) made publish() say when a pack has no video: spec_checks returns a "video" kind,
spec_warnings words it, the export screen maps it. It did not reach the path a SCHEDULED post takes. The
ticker calls scheduler.run_due, which calls manager.publish and then throws the checks away: the queue item
records "reminded" and the snackbar says "Exported - post it by hand", so a project whose video was deleted or
never rendered tells him at fire time to go and post a pack that contains no video.

Measured on the real path: scheduler.add on an unlinked platform, then run_due with a project whose
video_path does not exist. The item's record was {"happened": "reminded"} and nothing in it named the missing
video.
"""
import datetime
import os

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import scheduler


def _scheduled_project(tmp_path, video_exists=False):
    """A project saved on disk, with a video path that may or may not have a file behind it."""
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    video = tmp_path / "video.mp4"
    if video_exists:
        video.write_bytes(b"\x00" * 64)
    p = Project(title="مشروع بلا فيديو", lang="ar", aspect="9:16", video_path=str(video),
                caption_text="نص")
    path = str(tmp_path / "proj.json")
    p.save(path)
    return path


def _fire(tmp_path, video_exists=False):
    path = _scheduled_project(tmp_path, video_exists)
    when = datetime.datetime.now() + datetime.timedelta(seconds=1)
    it = scheduler.add(path, "telegram", when, title="مشروع بلا فيديو")
    done = scheduler.run_due(str(tmp_path / "out"), now=when + datetime.timedelta(minutes=1))
    assert [d["id"] for d in done] == [it["id"]], f"the item did not fire: {done}"
    return done[0]


def test_a_scheduled_export_with_no_video_records_that_it_has_nothing_to_post(tmp_path):
    it = _fire(tmp_path, video_exists=False)
    checks = it.get("checks") or []
    named = [c for c in checks if c.get("kind") == "video"]
    assert named, (f"the queue item for a pack with no video recorded nothing about it: {it} - at fire time "
                   f"the app told the user to go and post a pack that has no video in it")
    assert it["happened"] != "reminded", (
        f"the record claims a plain reminder, which the app reads as 'exported, post it by hand': {it}")


def test_the_sentence_the_timer_says_names_the_missing_video(tmp_path):
    """The queue record is not enough: the snackbar is what he actually sees when it fires."""
    from gexocreator.ui.app import ticker_says
    it = _fire(tmp_path, video_exists=False)
    assert ticker_says(it["happened"]) == "warn_video", it
    assert ticker_says("reminded") == "reminded"
    assert ticker_says("posted") == "done"


def test_a_scheduled_export_with_its_video_still_reads_as_a_plain_reminder(tmp_path):
    """The guard beside it: a pack that has its video must not start claiming a problem it does not have."""
    it = _fire(tmp_path, video_exists=True)
    assert not [c for c in (it.get("checks") or []) if c.get("kind") == "video"], it
    assert it["happened"] == "reminded", it
