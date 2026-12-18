"""What a stopped run left behind, in words, for the person who comes back later.

Measured 2026-12-18: a five-scene run stopped when the voice quota ran out, and the project was left at stage
"script" with one WAV. Opening it the next morning said "This project stopped before its video. Continue
finishes it without voicing the finished scenes again." - the fact and not the cause, although the cause had
been in hand at the moment of failure and was thrown away.

So the cause is recorded on the project, and when the cause is a wait with a known end the card says what to
do now: "try again after 10:00 tomorrow" is actionable, a bare time leaves someone pressing a button that
will fail again.
"""
import datetime as dt

from .errors import classify, friendly, reset_local


def _wait_text(exc, lang: str, now: dt.datetime) -> tuple:
    """(until_iso, spoken) for a failure that says how long to wait, or ("", "") for one that does not."""
    wait = getattr(exc, "retry_after", None)
    if not wait:
        return "", ""
    try:
        until = now + dt.timedelta(seconds=float(wait))
    except (TypeError, ValueError):
        return "", ""
    if getattr(exc, "per_day", False):
        # A daily allowance comes back at midnight Pacific, which reset_local turns into this machine's clock.
        spoken = reset_local(lang, now=until)
    else:
        spoken = until.astimezone().strftime("%H:%M") if until.tzinfo else until.strftime("%H:%M")
    return until.isoformat(timespec="seconds"), spoken


def record_stop(p, exc, lang: str = "en", now: dt.datetime = None) -> dict:
    """Keep why a run stopped on the project itself, so it is still there tomorrow."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    until, spoken = _wait_text(exc, lang, now)
    p.stopped = {"kind": classify(exc), "sentence": friendly(exc, lang),
                 "until": until, "until_spoken": spoken}
    return p.stopped


def resume_sentences(p, lang: str = "en", now: dt.datetime = None) -> list:
    """The lines a resumed project adds under "this project stopped": the cause, then what to do now."""
    from .i18n import t
    got = getattr(p, "stopped", None) or {}
    if not got.get("sentence"):
        return []
    lines = [got["sentence"]]
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    until = got.get("until") or ""
    if until:
        try:
            when = dt.datetime.fromisoformat(until)
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt.timezone.utc)
        except ValueError:
            when = None
        if when is not None and when > now:
            if got.get("until_spoken"):
                lines.append(t(lang, "try_again_after").format(when=got["until_spoken"]))
            return lines
    if got.get("kind") == "quota":
        # A quota the plan will not clear on its own: the cause sentence already says to check the plan and
        # billing and press Retry once it resets. Adding "try again now" contradicted it in the running app on
        # 2026-12-18, and it is the second sentence a person follows.
        return lines
    lines.append(t(lang, "try_again_now"))
    return lines
