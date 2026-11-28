"""Export packs and reminders for platforms without direct publishing."""
from __future__ import annotations
import datetime, json, os, shutil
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


def spec_warnings(project, platform_id, seconds):
    plat = PLATFORMS[platform_id]
    w = []
    if project.aspect not in plat.aspects:
        w.append(f"aspect {project.aspect} not ideal for {plat.name}; use {', '.join(plat.aspects)}")
    if seconds > plat.max_seconds:
        w.append(f"video is {seconds:.0f}s, {plat.name} max is {plat.max_seconds}s")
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


def reminder_ics(project, platform_id, when: datetime.datetime) -> str:
    plat = PLATFORMS[platform_id]
    z = lambda x: x.strftime("%Y%m%dT%H%M%S")
    end = when + datetime.timedelta(minutes=15)
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//GexoCreator//EN", "BEGIN:VEVENT",
        f"UID:{project.id}-{platform_id}@gexocreator", f"DTSTAMP:{z(datetime.datetime.utcnow())}Z",
        f"DTSTART:{z(when)}", f"DTEND:{z(end)}", f"SUMMARY:Post '{project.title}' on {plat.name}",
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
