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


def add(project_json: str, platform_id: str, when: datetime.datetime):
    items = load()
    it = {"id": uuid.uuid4().hex[:8], "project": project_json, "platform": platform_id,
          "when": when.isoformat(timespec="seconds"), "status": "pending", "result": ""}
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
            r = manager.publish(p, it["platform"], naming.export_dir(p, out_dir))
            it["status"], it["result"] = r["status"], str(r["detail"])
        except Exception as e:
            it["status"], it["result"] = "failed", str(e)[:200]
        done.append(it)
    if done:
        _save(items)
    return done
