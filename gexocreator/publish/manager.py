"""Decides per platform: direct post if linked, else export + reminder."""
from __future__ import annotations
import copy, datetime, os
from ..core import config
from .platforms import PLATFORMS
from .direct import PUBLISHERS
from .export import export_pack, save_reminder, video_seconds, spec_checks, pack_video


def creds_for(pid):
    plat = PLATFORMS[pid]
    c = {f: config.get_secret(f"{pid}_{f}") for f in plat.fields}
    return c if plat.fields and all(c.values()) else None


def is_linked(pid):
    return pid in PUBLISHERS and creds_for(pid) is not None


def link(pid, values: dict):
    for k, v in values.items():
        config.set_secret(f"{pid}_{k}", v)


def publish(project, pid, out_dir, seconds=0.0, remind_in_hours=1):
    """Returns dict(status=posted|exported, detail=...). Falls back to export on direct failure."""
    vid, vaspect = pack_video(project, pid)
    if vid and vid != project.video_path:
        # a variant rendered for this platform: post that file, and tell the platform its real shape
        project = copy.deepcopy(project)
        project.video_path, project.aspect = vid, vaspect
    if is_linked(pid):
        try:
            return {"status": "posted", "detail": PUBLISHERS[pid](project, creds_for(pid))}
        except Exception as e:  # keep the user's work: fall back to export
            err = str(e)
    else:
        err = ""
    if not seconds:
        seconds = video_seconds(project.video_path)
    d = export_pack(project, pid, out_dir, seconds)
    ics = save_reminder(project, pid, datetime.datetime.now() + datetime.timedelta(hours=remind_in_hours), out_dir)
    return {"status": "exported", "detail": d, "reminder": ics, "error": err,
            "checks": spec_checks(project, pid, seconds)}
