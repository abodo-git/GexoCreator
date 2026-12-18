"""A project opened later says whether a run is going, finished, or stopped without finishing.

Measured 2026-12-18: a five-scene run was started in the app, the tab was closed 20 seconds later, and the run
went on to finish server-side. Coming back, the screen showed the previous project and nothing said a run was
in progress or had finished - the person has to open the project to find out, and if they open it mid-run they
see a half-written script with no explanation. That is the same silence as the empty text_model and the log
full of test noise, in a third place.

The record already knows the stage. What it did not keep is that a run is *running*: when one starts, the
project says so and when it started; when it ends - finished or stopped - that mark is cleared and the stage or
the stopped reason takes over.
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import stopped                    # noqa: E402
from gexocreator.core.project import Project            # noqa: E402

NOW = dt.datetime(2026, 12, 18, 12, 0, 0, tzinfo=dt.timezone.utc)


def test_a_run_that_is_going_says_so_and_since_when():
    p = Project(idea="an idea", lang="en")
    p.running_since = (NOW - dt.timedelta(minutes=2)).isoformat(timespec="seconds")
    said = " ".join(stopped.progress_sentences(p, "en", now=NOW)).lower()
    assert "going" in said or "running" in said, said
    assert ":" in said, f"the line does not say since when: {said!r}"


def test_a_mark_left_behind_by_a_run_that_never_finished_is_not_a_run_that_is_going():
    p = Project(idea="an idea", lang="en")
    p.running_since = (NOW - dt.timedelta(hours=3)).isoformat(timespec="seconds")
    said = " ".join(stopped.progress_sentences(p, "en", now=NOW)).lower()
    assert "going" not in said and "running" not in said, said
    assert said.strip(), "an old mark said nothing at all"


def test_a_finished_project_says_nothing_extra():
    p = Project(idea="an idea", lang="en")
    p.stage = "video"
    assert stopped.progress_sentences(p, "en", now=NOW) == []


def test_the_arabic_line_is_arabic():
    p = Project(idea="فكرة", lang="ar")
    p.running_since = (NOW - dt.timedelta(minutes=1)).isoformat(timespec="seconds")
    lines = stopped.progress_sentences(p, "ar", now=NOW)
    assert lines and any(any("\u0600" <= ch <= "\u06ff" for ch in ln) for ln in lines), lines
