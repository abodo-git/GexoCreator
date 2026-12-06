"""Publish queue. Items persist in schedule.json; run_due() publishes (or exports + reminds) what is due."""
from __future__ import annotations
import datetime, json, os, uuid
from ..core import config
from ..core import naming
from ..core.project import Project
from . import manager


def _file():
    return config.path("schedule.json")


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def _save(items):
    with open(_file(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def add(project_json: str, platform_id: str, when: datetime.datetime, title: str = ""):
    items = load()
    # What the user was told when he pressed Schedule, and what actually happened, are two fields even when
    # they agree: months later the record has to answer "did we promise this man a post?". On a platform
    # with no account the app can only export the pack and remind him to post it by hand.
    # the title is kept with the item: the queue row shows what he scheduled even if the project file is
    # moved or deleted before the time comes, where the row would otherwise fall back to a file name
    it = {"id": uuid.uuid4().hex[:8], "project": project_json, "platform": platform_id, "title": title,
          "when": when.isoformat(timespec="seconds"), "status": "pending", "result": "",
          "promised": "post" if manager.is_linked(platform_id) else "remind", "happened": ""}
    items.append(it); _save(items)
    return it


def remove(item_id: str):
    _save([i for i in load() if i["id"] != item_id])


def run_due(out_dir: str, now: datetime.datetime | None = None):
    now = now or datetime.datetime.now()
    items, done = load(), []
    for it in items:
        if it["status"] != "pending" or datetime.datetime.fromisoformat(it["when"]) > now:
            continue
        try:
            p = Project.load(it["project"])
            # decided now, not when it was scheduled: an account linked or removed in between changes what
            # the app can do, and the record says what it did.
            linked = manager.is_linked(it["platform"])
            r = manager.publish(p, it["platform"], naming.export_dir(p, out_dir))
            it["status"], it["result"] = r["status"], str(r["detail"])
            if r["status"] == "posted":
                it["happened"] = "posted"
            elif not linked:
                it["happened"] = "reminded"       # exported, and he posts it by hand
            else:
                it["happened"] = "exported"       # linked, and the post fell back to a pack
        except Exception as e:
            it["status"], it["result"], it["happened"] = "failed", str(e)[:200], "failed"
        done.append(it)
    if done:
        _save(items)
    return done
