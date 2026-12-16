"""Export packs and reminders for platforms without direct publishing."""
from __future__ import annotations
import datetime, json, os, shutil, subprocess
from .platforms import PLATFORMS
from ..core import atomic


def caption_fit(platform_id, caption, hashtags):
    """The caption a platform will actually accept, and what had to go to get there.

    The user's text is never silently shortened: the caller gets the exact text
    plus how many characters it lost, so the screen can say it before posting."""
    plat = PLATFORMS[platform_id]
    caption = (caption or "").strip()
    tags = [t for t in (hashtags or []) if t]
    full = (caption + "\n\n" + " ".join(tags)).strip() if tags else caption
    limit = plat.max_caption
    if len(full) <= limit:
        return {"text": full, "limit": limit, "truncated": False, "cut": None, "lost": 0, "dropped_tags": []}
    room = limit - 1                       # one character is kept for the ellipsis
    if len(caption) <= room:
        # the caption itself fits: drop hashtags from the end until the post fits
        hs = list(tags)
        while hs and len((caption + "\n\n" + " ".join(hs)).strip()) > limit:
            hs.pop()
        text = (caption + "\n\n" + " ".join(hs)).strip()
        return {"text": text, "limit": limit, "truncated": True, "cut": "tags",
                "lost": len(full) - len(text), "dropped_tags": tags[len(hs):]}
    cut = caption[:room]
    sp = cut.rfind(" ")
    if sp >= room - 24 and sp > 0:          # land on a word boundary when one is near the limit
        cut = cut[:sp]
    cut = cut.rstrip(" ,;:،؛-")
    text = cut + "\u2026"
    return {"text": text, "limit": limit, "truncated": True, "cut": "text",
            "lost": len(full) - len(text), "dropped_tags": tags}


def fit_caption(p, caption, hashtags):
    return caption_fit(p, caption, hashtags)["text"]


def _cover_path(video_path: str) -> str:
    from ..video.cover import cover_path
    return cover_path(video_path)


def pack_video(project, platform_id):
    """The file this platform should get, and the aspect it is really in."""
    plat = PLATFORMS[platform_id]
    for a in plat.aspects:
        if a == project.aspect:
            return project.video_path, a
    for a in plat.aspects:
        v = (project.variants or {}).get(a)
        if v and os.path.exists(v):
            return v, a
    return project.video_path, project.aspect


def spec_checks(project, platform_id, seconds, pack=False):
    """The spec mismatches, as data, so the app can say them in the user's language.

    `pack=True` is the pack's own account of itself. The cover is checked only there: a direct post never
    sends cover.png (nothing in publish/direct.py reads it), so a project with no cover is a pack missing a
    part, not a post missing one - and saying it about every post would turn an ordinary post into a warning
    for a file the post was never going to use."""
    plat = PLATFORMS[platform_id]
    out = []
    vid, packed = pack_video(project, platform_id)
    # The pack is built even when the video is gone - the caption and the spec are still worth having - but
    # then it is a pack with nothing to post, and until 2026-12-11 nothing said so: the folder existed, the
    # caption and spec were in it, publish() said "exported", and the reminder told the user to post a file
    # that was not there.
    if not vid or not os.path.exists(vid):
        out.append({"kind": "video", "missing": True, "path": vid or ""})
    if vid and os.path.exists(vid) and not seconds:
        # Zero seconds is what video_seconds() returns for anything ffprobe cannot read, and the length check
        # below is `if seconds and seconds > max`, so an unmeasured video passed it: the post went out and the
        # platform was the thing that answered, with words that never mention how long the video was. The
        # length is unknown, not short - said as a warning, not a refusal, because a machine where every
        # measurement fails must still be able to post.
        out.append({"kind": "length_unknown", "path": vid})
    if vid and os.path.exists(vid) and pack and not os.path.exists(_cover_path(vid)):
        # The cover is a part of the pack, and a missing one used to leave no trace at all: the folder held
        # the video, the caption and the spec, nothing in the spec mentioned the thumbnail, and the pack read
        # as complete. A missing video at least says so - a missing cover with no word is worse, because the
        # post goes out with whatever thumbnail the platform invents. Parent, 2026-12-15: "الحزمة الناقصة
        # تقول أي جزء نقص، لا أن تنقص وحدها."
        out.append({"kind": "cover", "missing": True, "path": _cover_path(vid)})
    if packed not in plat.aspects:
        out.append({"kind": "aspect", "aspect": packed, "ok": ", ".join(plat.aspects)})
    if seconds and seconds > plat.max_seconds:
        out.append({"kind": "length", "seconds": int(round(seconds)), "max": plat.max_seconds})
    cf = caption_fit(platform_id, project.caption_text or project.title, project.hashtags)
    if cf["cut"] == "tags":
        out.append({"kind": "tags", "limit": plat.max_caption, "dropped": len(cf["dropped_tags"])})
    elif cf["cut"] == "text":
        out.append({"kind": "caption", "limit": plat.max_caption, "lost": cf["lost"]})
    return out


def spec_warnings(project, platform_id, seconds):
    plat = PLATFORMS[platform_id]
    w = []
    if project.backend == "stand-in":
        w.append("rendered with the stand-in backend (no Gemini key): the script and the voice are placeholders")
    for c in spec_checks(project, platform_id, seconds, pack=True):
        if c["kind"] == "video":
            w.append(f"the video file is missing, so this pack has nothing to post: {c['path'] or 'no path'}")
        elif c["kind"] == "length_unknown":
            w.append(f"the video's length could not be measured, so {plat.name}'s limit was not checked: "
                     f"{c['path'] or 'no path'}")
        elif c["kind"] == "cover":
            w.append(f"the cover image is missing, so this pack has no thumbnail: {c['path'] or 'no path'}")
        elif c["kind"] == "aspect":
            w.append(f"aspect {c['aspect']} not ideal for {plat.name}; use {c['ok']}")
        elif c["kind"] == "length":
            w.append(f"video is {c['seconds']}s, {plat.name} max is {c['max']}s")
        elif c["kind"] == "tags":
            n = c["dropped"]
            w.append(f"{n} hashtag{'s' if n != 1 else ''} dropped to fit {plat.name} {c['limit']} characters")
        else:
            w.append(f"caption cut to {plat.name} limit of {c['limit']} characters, {c['lost']} lost")
    return w


def _drop_stale(d, name):
    """The pack folder is per platform and reused. A file the previous export left is not this export's
    video or cover, and leaving it there makes a pack that reads as one project and posts another's.
    Returns True when the folder no longer holds a stale file under that name."""
    path = os.path.join(d, name)
    try:
        if os.path.exists(path):
            os.remove(path)
        return True
    except OSError:
        return False


def export_pack(project, platform_id, out_dir, seconds=0.0):
    """Creates out_dir/<platform>/{video.mp4, cover.png, caption.txt, spec.json}. Returns the folder."""
    d = os.path.join(out_dir, platform_id)
    os.makedirs(d, exist_ok=True)
    vid, vaspect = pack_video(project, platform_id)
    stale = []
    if vid and os.path.exists(vid):
        atomic.copy(vid, os.path.join(d, "video.mp4"), meta=True)
        from ..video.cover import cover_path
        if os.path.exists(cover_path(vid)):
            atomic.copy(cover_path(vid), os.path.join(d, "cover.png"), meta=True)
        elif not _drop_stale(d, "cover.png"):
            stale.append("cover.png")
    else:
        for name in ("video.mp4", "cover.png"):
            if not _drop_stale(d, name):
                stale.append(name)
    cf = caption_fit(platform_id, project.caption_text or project.title, project.hashtags)
    atomic.write_text(os.path.join(d, "caption.txt"), cf["text"])
    plat = PLATFORMS[platform_id]
    # Both numbers, because the pack is read a week later on a screen that has no idea what was measured
    # then: the duration of THIS video and the limit it was checked against. A zero duration is what the
    # pack is handed when the file could not be measured, so it is recorded as not measured rather than as
    # a 0s video that fits every platform.
    measured = float(seconds or 0)
    length = {"seconds": round(measured, 1) if measured > 0 else None,
              "limit_seconds": plat.max_seconds,
              "checked": measured > 0,
              "over_limit": bool(measured > 0 and measured > plat.max_seconds)}
    warnings = spec_warnings(project, platform_id, seconds)
    if stale:
        warnings.append(f"this folder still holds a previous export's {', '.join(stale)} and it could not be "
                        f"removed, so do not post it: it is not this project's")
    atomic.write_json(os.path.join(d, "spec.json"), {"platform": plat.name, "title": project.title,
                   "aspect": vaspect,
                   "length": length,
                   "backend": project.backend or "unknown",
                   "stand_in": project.backend == "stand-in",
                   "caption": {"characters": len(cf["text"]), "limit": cf["limit"], "truncated": cf["truncated"]},
                   "warnings": warnings, "note": plat.note}, indent=2)
    return d


def video_seconds(path: str) -> float:
    """Real length of the rendered file, so the per-platform limits are checked against it."""
    if not path or not os.path.exists(path):
        return 0.0
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def _ics_escape(value: str) -> str:
    """Escape a TEXT value the way RFC 5545 asks: backslash, semicolon, comma, newlines."""
    s = str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return s.replace("\r\n", "\\n").replace("\n", "\\n")


def _ics_line(name: str, value: str) -> str:
    """One property, folded at 75 octets with a leading space on continuation lines."""
    s = name + ":" + _ics_escape(value)
    lines, cur = [], ""
    for ch in s:
        if len((cur + ch).encode("utf-8")) > 74:      # 75 octets minus the folding space
            lines.append(cur); cur = ch
        else:
            cur += ch
    lines.append(cur)
    return "\r\n ".join(lines)


def reminder_ics(project, platform_id, when: datetime.datetime) -> str:
    plat = PLATFORMS[platform_id]
    z = lambda x: x.strftime("%Y%m%dT%H%M%S")
    end = when + datetime.timedelta(minutes=15)
    summary = _ics_line("SUMMARY", "Post '" + str(project.title) + "' on " + plat.name)
    # The reminder rings at the hour he promised to post, so it is the last thing that tells him what to do.
    # It said "Export pack is ready. Upload the video" for a pack with no video in it - the fourth path on
    # this seam to promise a post that cannot happen (see tests/test_promise_paths.py).
    vid, _packed = pack_video(project, platform_id)
    if not vid or not os.path.exists(vid):
        # folded like every other property: a long DESCRIPTION that ignores the 75-octet rule breaks the
        # calendar file, which is how this line was caught (tests/test_publish.py)
        description = _ics_line("DESCRIPTION", "Export pack has no video file in it - there is nothing to post. "
                                               "Re-render the project, then export again.")
    else:
        description = _ics_line("DESCRIPTION", "Export pack is ready. Upload the video and paste the caption.")
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//GexoCreator//EN", "BEGIN:VEVENT",
        f"UID:{project.id}-{platform_id}@gexocreator", f"DTSTAMP:{z(datetime.datetime.utcnow())}Z",
        f"DTSTART:{z(when)}", f"DTEND:{z(end)}", summary, description,
        "BEGIN:VALARM", "TRIGGER:-PT0M", "ACTION:DISPLAY", "DESCRIPTION:GexoCreator reminder", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])


def save_reminder(project, platform_id, when, out_dir):
    d = os.path.join(out_dir, platform_id)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "reminder.ics")
    atomic.write_text(p, reminder_ics(project, platform_id, when), newline="")
    return p
