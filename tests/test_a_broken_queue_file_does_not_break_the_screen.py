"""A queue file the app cannot read must not take the projects screen with it.

scheduler.load() opens schedule.json and returns json.load(f); only FileNotFoundError is caught. A file that is
half-written, hand-edited or truncated raises JSONDecodeError, and scheduled_section() in ui/app.py calls
load() while building the projects screen - so the screen the user opens to see his projects raises while it is
being built. He never touched that file, and nothing on screen says a queue exists or that it is broken.

Two halves, one loss: the app has to survive a file it cannot read, and it has to say which file it could not
read instead of showing him an empty queue as if the file were empty.
"""
import json
import os

from gexocreator.core import config
from gexocreator.publish import scheduler


def _broken(tmp_path):
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    with open(scheduler._file(), "w", encoding="utf-8") as f:
        f.write('{"not": "a list"')      # truncated mid-write


def test_load_survives_a_file_it_cannot_read(tmp_path):
    _broken(tmp_path)
    assert scheduler.load() == []


def test_the_broken_file_is_kept_not_deleted(tmp_path):
    """Nothing is thrown away: the rows in it are his commitments, and a rename leaves them recoverable."""
    _broken(tmp_path)
    scheduler.load()
    kept = [p for p in os.listdir(config.HOME) if p.startswith("schedule.json")]
    assert any(p != "schedule.json" for p in kept), kept


def test_the_screen_is_told_the_file_is_unreadable(tmp_path):
    _broken(tmp_path)
    scheduler.load()
    assert scheduler.unreadable() is not None, "the app has no way to know the queue file is broken"
    assert "schedule.json" in scheduler.unreadable()


def test_the_sentence_says_which_file_and_that_it_was_kept():
    """The words the screen shows, in both languages: which file, and that nothing was thrown away."""
    from gexocreator.core.i18n import t
    assert t("en", "queue_unreadable") == ("the scheduled queue could not be read - the file was kept as {name}")
    assert t("ar", "queue_unreadable") == ("تعذّر قراءة طابور النشر - حُفظ الملف باسم {name}")
