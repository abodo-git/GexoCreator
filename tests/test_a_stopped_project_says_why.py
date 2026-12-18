"""A project that stopped says why, and what to do now - not only when.

Measured 2026-12-18: a five-scene run stopped when the voice quota ran out (429 on gemini-3.8-flash-lite-tts,
free tier, ten requests a day, retry in 6h38m). The card that was meant to say so crashed on a closed page, and
the project was left at stage "script" with one WAV. Opening it the next morning showed "This project stopped
before its video. Continue finishes it without voicing the finished scenes again." - the fact, and not the
cause. The cause had been in hand at the moment of failure and was thrown away.

Two rules:
  - the cause is recorded on the project, so the person who comes back later reads it too;
  - when the cause is a wait with a known end, the card says what to do now ("try again after 10:00"), because
    a time on its own leaves someone sitting in front of a button that will fail again.
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import stopped                    # noqa: E402
from gexocreator.core.gemini import QuotaError          # noqa: E402
from gexocreator.core.project import Project            # noqa: E402

NOW = dt.datetime(2026, 12, 18, 3, 21, 34)


def test_a_quota_stop_records_the_cause_and_when_it_returns():
    p = Project(idea="an idea", lang="en")
    ex = QuotaError("HTTP 429: quota exceeded", retry_after=6 * 3600 + 38 * 60, limit=10,
                    model="gemini-3.8-flash-lite-tts", per_day=True)
    stopped.record_stop(p, ex, "en", now=NOW)
    assert p.stopped, "nothing was recorded about why the run stopped"
    assert p.stopped["kind"] == "quota_wait", p.stopped
    assert p.stopped["sentence"], p.stopped
    assert p.stopped["until"], "the time the quota returns was not kept"


def test_the_card_says_what_to_do_now_when_the_wait_has_a_known_end():
    p = Project(idea="an idea", lang="en")
    ex = QuotaError("HTTP 429: quota exceeded", retry_after=6 * 3600 + 38 * 60, limit=10,
                    model="gemini-3.8-flash-lite-tts", per_day=True)
    stopped.record_stop(p, ex, "en", now=NOW)
    lines = stopped.resume_sentences(p, "en", now=NOW)
    joined = " ".join(lines).lower()
    assert "try again after" in joined, f"the card does not say what to do now: {lines!r}"
    assert any(":" in ln for ln in lines), f"no clock time in the card: {lines!r}"


def test_a_wait_that_has_already_passed_does_not_tell_someone_to_wait():
    p = Project(idea="an idea", lang="en")
    ex = QuotaError("HTTP 429: quota exceeded", retry_after=60, limit=10,
                    model="gemini-3.8-flash-lite-tts", per_day=True)
    stopped.record_stop(p, ex, "en", now=NOW)
    later = NOW + dt.timedelta(hours=7)
    joined = " ".join(stopped.resume_sentences(p, "en", now=later)).lower()
    assert "try again after" not in joined, "the card still tells someone to wait for a time that has passed"


def test_another_kind_of_stop_records_its_own_cause_and_no_wait():
    p = Project(idea="an idea", lang="en")
    stopped.record_stop(p, RuntimeError("ffmpeg not found"), "en", now=NOW)
    assert p.stopped["kind"] == "ffmpeg", p.stopped
    assert not p.stopped.get("until"), p.stopped
    lines = stopped.resume_sentences(p, "en", now=NOW)
    assert lines and "try again after" not in " ".join(lines).lower(), lines


def test_an_arabic_stop_speaks_arabic():
    p = Project(idea="فكرة", lang="ar")
    ex = QuotaError("HTTP 429: quota exceeded", retry_after=6 * 3600, limit=10,
                    model="gemini-3.8-flash-lite-tts", per_day=True)
    stopped.record_stop(p, ex, "ar", now=NOW)
    lines = stopped.resume_sentences(p, "ar", now=NOW)
    assert any(any("\u0600" <= ch <= "\u06ff" for ch in ln) for ln in lines), (
        f"an Arabic project's card came back without Arabic: {lines!r}")


def test_a_project_that_never_stopped_gets_no_extra_lines():
    assert stopped.resume_sentences(Project(idea="x", lang="en"), "en", now=NOW) == []


def test_a_quota_that_waiting_will_not_clear_does_not_say_try_again_now():
    """Measured 2026-12-18 in the running app: the card said "Gemini's daily quota looks used up. Waiting will
    not clear it: check the plan and billing on this key" and then, underneath, "Try again now." Two
    sentences that contradict each other, and the second one is the one a person will follow."""
    p = Project(idea="an idea", lang="en")
    ex = QuotaError("HTTP 429: quota exceeded for this plan", limit=20, model="gemini-3.6-flash")
    stopped.record_stop(p, ex, "en", now=NOW)
    lines = stopped.resume_sentences(p, "en", now=NOW)
    joined = " ".join(lines).lower()
    assert "try again now" not in joined, f"the card contradicts its own cause: {lines!r}"


def test_a_failure_that_might_clear_on_its_own_still_says_try_again_now():
    p = Project(idea="an idea", lang="en")
    stopped.record_stop(p, RuntimeError("connection reset by peer"), "en", now=NOW)
    assert "try again now" in " ".join(stopped.resume_sentences(p, "en", now=NOW)).lower()
