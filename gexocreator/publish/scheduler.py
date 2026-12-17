"""Publish queue. Items persist in schedule.json; run_due() publishes (or exports + reminds) what is due."""
from __future__ import annotations
import datetime, json, os, uuid
from ..core import atomic, config
from ..core import naming
from ..core.project import Project
from . import manager


def _file():
    return config.path("schedule.json")


# The queue file the app could not read, once it has met one. A module-level fact rather than an exception:
# the screen calls load() while it is being built, and a raise there takes the whole projects screen with it.
_UNREADABLE = {"path": None}


def unreadable():
    """The queue file the app could not read (kept on disk under this name), or None."""
    return _UNREADABLE["path"]


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except (json.JSONDecodeError, UnicodeDecodeError):
        # A half-written or hand-edited file used to raise out of here and out of the projects screen that
        # calls this while building. The rows in it are his commitments, so nothing is thrown away: the file is
        # moved aside under a name that says what happened, the queue starts empty, and the screen can say
        # which file it could not read instead of showing an empty queue as if the file were empty.
        bad = f"{_file()}.unreadable-{datetime.datetime.now():%Y%m%d-%H%M%S}"
        try:
            os.replace(_file(), bad)
        except OSError:
            bad = _file()
        _UNREADABLE["path"] = bad
        return []


def _save(items):
    atomic.write_json(_file(), items, indent=2)


def add(project_json: str, platform_id: str, when: datetime.datetime, title: str = ""):
    items = load()
    # What the user was told when he pressed Schedule, and what actually happened, are two fields even when
    # they agree: months later the record has to answer "did we promise this man a post?". On a platform
    # with no account the app can only export the pack and remind him to post it by hand.
    # the title is kept with the item: the queue row shows what he scheduled even if the project file is
    # moved or deleted before the time comes, where the row would otherwise fall back to a file name
    # The zone is part of the promise. A bare wall clock cannot answer "was that 15:00 here or 15:00 where
    # he will be", and comparing it to a bare clock only holds while the machine's zone stays put - Egypt
    # moved back onto DST in 2023, so a post scheduled across a shift fires an hour off. A naive time is
    # read as this machine's local time, which is what the user was looking at when he typed it.
    if when.tzinfo is None:
        when = when.astimezone()
    it = {"id": uuid.uuid4().hex[:8], "project": project_json, "platform": platform_id, "title": title,
          "when": when.isoformat(timespec="seconds"), "status": "pending", "result": "",
          "promised": "post" if manager.can_attempt(platform_id) else "remind", "happened": ""}
    items.append(it); _save(items)
    return it


def remove(item_id: str):
    _save([i for i in load() if i["id"] != item_id])


def _aware(when: datetime.datetime) -> datetime.datetime:
    """The instant this wall clock meant: an item with no offset (one written before the zone was recorded)
    is read as this machine's local time, which is the clock it was typed against."""
    return when if when.tzinfo is not None else when.astimezone()


# How late a scheduled post may still go out on its own. A closed laptop overnight is the ordinary case and
# is what he wanted. Three days is not: the post would land in a feed that has moved on, at a time nobody
# chose, with the row he is reading saying it was due Monday. Past this, the item is recorded as missed and
# not posted - the app says so instead of deciding for him.
MISSED_AFTER_HOURS = 6


def _late_words(delta: datetime.timedelta) -> str:
    hours = int(delta.total_seconds() // 3600)
    if hours >= 48:
        return f"{hours // 24} days"
    return f"{hours} hours" if hours != 1 else "1 hour"


def run_due(out_dir: str, now: datetime.datetime | None = None):
    now = _aware(now or datetime.datetime.now())
    items, done = load(), []
    # A row left saying "posting" means the app wrote down that it was about to publish and never wrote down what
    # happened. The post may be public or not; posting it again is the one answer that can be wrong twice. It is
    # reported as uncertain and left alone.
    for it in items:
        if it.get("status") == "posting":
            it["status"], it["happened"] = "uncertain", "uncertain"
            it["result"] = "the app could not record whether this post went out"
            done.append(it)
    for it in items:
        if it["status"] != "pending":
            continue
        # A row whose time cannot be read used to raise out of run_due entirely, and the ticker swallows that
        # (ui/app.py: `except Exception: pass`): nothing else in the queue ran, nothing was recorded, and the
        # row still said "Scheduled" with a time that had passed, every minute, with no word about why. One
        # unreadable row is that row's problem - it is recorded as failed with its own reason, and the rest of
        # the queue keeps its promises.
        try:
            due = _aware(datetime.datetime.fromisoformat(it["when"]))
        except (TypeError, ValueError):
            it["status"], it["happened"] = "failed", "failed"
            it["result"] = f"the time on this row cannot be read: {it.get('when')!r}"
            done.append(it)
            continue
        if due > now:
            continue
        late = now - due
        if late > datetime.timedelta(hours=MISSED_AFTER_HOURS):
            # not posted, and not deleted either: the row stays until he dismisses it, because an item that
            # disappears is an item he will conclude was posted
            it["status"], it["happened"] = "missed", "missed"
            it["result"] = (f"due {due.strftime('%Y-%m-%d %H:%M')}, {_late_words(late)} late - not posted")
            done.append(it)
            continue
        # Write ahead of the post: the row says "posting" on disk before the publisher is called, so a result that
        # cannot be written leaves "posting" rather than "pending". Without this, a failed save at the end of the
        # run left the file saying "pending" and the next tick published the same post a second time.
        it["status"] = "posting"
        try:
            _save(items)
        except OSError:
            it["status"] = "pending"          # nothing was published, so nothing has to be recorded
            continue
        try:
            p = Project.load(it["project"])
            # decided now, not when it was scheduled: an account linked or removed in between changes what
            # the app can do, and the record says what it did.
            linked = manager.can_attempt(it["platform"])
            r = manager.publish(p, it["platform"], naming.export_dir(p, out_dir))
            it["status"], it["result"] = r["status"], str(r["detail"])
            # the checks are the pack's own account of itself, and the queue keeps them: a pack with no
            # video has nothing to post, and telling the user to go and post it is the same lie the export
            # screen stopped telling on 2026-12-11. The scheduled path never carried them until now.
            it["checks"] = r.get("checks") or []
            empty = any(c.get("kind") == "video" for c in it["checks"])
            if r["status"] == "uncertain":
                # the publisher raised and it was not a credential refusal: the post may be public
                it["happened"] = "uncertain"
            elif r["status"] == "posted":
                it["happened"] = "posted"
            elif not linked:
                # exported, and he posts it by hand - unless the pack has nothing to post, which is a
                # different thing to tell him and a different thing to have on the record
                it["happened"] = "reminded_incomplete" if empty else "reminded"
            else:
                it["happened"] = "exported"       # linked, and the post fell back to a pack
        except Exception as e:
            it["status"], it["result"], it["happened"] = "failed", str(e)[:200], "failed"
        done.append(it)
    if done:
        try:
            _save(items)
        except OSError:
            # The rows on disk still say "posting", and the next tick reports the unknown outcome instead of
            # posting again. A failure here is said by the row, not swallowed.
            pass
    return done
