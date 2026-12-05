"""Export packs and reminders for platforms without direct publishing."""
from __future__ import annotations
import datetime, json, os, shutil, subprocess
from .platforms import PLATFORMS


def fit_caption(p, caption, hashtags):
    plat = PLATFORMS[p]
    tags = " ".join(hashtags)
    text = f"{caption}\n\n{tags}".strip()
    if len(text) <= plat.max_caption:
        return text
    room = plat.max_caption - 1
    if len(caption) <= room:
        # drop hashtags from the end until it fits
        hs = list(hashtags)
        while hs and len(f"{caption}\n\n{' '.join(hs)}") > plat.max_caption:
            hs.pop()
        return f"{caption}\n\n{' '.join(hs)}".strip()
    return caption[:room - 1].rstrip() + "…"


def spec_checks(project, platform_id, seconds):
    """The spec mismatches, as data, so the app can say them in the user's language."""
    plat = PLATFORMS[platform_id]
    out = []
    if project.aspect not in plat.aspects:
        out.append({"kind": "aspect", "aspect": project.aspect, "ok": ", ".join(plat.aspects)})
    if seconds and seconds > plat.max_seconds:
        out.append({"kind": "length", "seconds": int(round(seconds)), "max": plat.max_seconds})
    return out


def spec_warnings(project, platform_id, seconds):
    plat = PLATFORMS[platform_id]
    w = []
    for c in spec_checks(project, platform_id, seconds):
        if c["kind"] == "aspect":
            w.append(f"aspect {c['aspect']} not ideal for {plat.name}; use {c['ok']}")
        else:
            w.append(f"video is {c['seconds']}s, {plat.name} max is {c['max']}s")
    return w


def export_pack(project, platform_id, out_dir, seconds=0.0):
    """Creates out_dir/<platform>/{video.mp4, caption.txt, spec.json}. Returns the folder."""
    d = os.path.join(out_dir, platform_id)
    os.makedirs(d, exist_ok=True)
    if project.video_path and os.path.exists(project.video_path):
        shutil.copy2(project.video_path, os.path.join(d, "video.mp4"))
    with open(os.path.join(d, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(fit_caption(platform_id, project.caption_text or project.title, project.hashtags))
    plat = PLATFORMS[platform_id]
    with open(os.path.join(d, "spec.json"), "w", encoding="utf-8") as f:
        json.dump({"platform": plat.name, "title": project.title, "aspect": project.aspect,
                   "warnings": spec_warnings(project, platform_id, seconds), "note": plat.note}, f, ensure_ascii=False, indent=2)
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
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//GexoCreator//EN", "BEGIN:VEVENT",
        f"UID:{project.id}-{platform_id}@gexocreator", f"DTSTAMP:{z(datetime.datetime.utcnow())}Z",
        f"DTSTART:{z(when)}", f"DTEND:{z(end)}", summary,
        "DESCRIPTION:Export pack is ready. Upload the video and paste the caption.",
        "BEGIN:VALARM", "TRIGGER:-PT0M", "ACTION:DISPLAY", "DESCRIPTION:GexoCreator reminder", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])


def save_reminder(project, platform_id, when, out_dir):
    d = os.path.join(out_dir, platform_id)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "reminder.ics")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(reminder_ics(project, platform_id, when))
    return p
