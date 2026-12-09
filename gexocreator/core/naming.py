"""Every file a project writes is named from its title.

The id stays the internal key: it is what the JSON carries, what the UI compares and what a copy gets.
The file names are the part a person actually sees - in a folder, in an export pack, in an error that
says "nothing could open this file" - so they carry the title instead of eight hex characters.

One function builds each name, so a surface that shows a file and the code that writes it cannot drift
apart. The id is appended only when another project already holds the title, which keeps two projects
called "Sleep tips" from overwriting each other without putting a hash on every file.
"""
from __future__ import annotations
import json, os, re
from . import atomic

MAX = 60


def slug(text: str) -> str:
    """A title as a file name: letters in any script, digits and single dashes, nothing else."""
    kept = []
    for ch in text or "":
        if ch.isalnum():
            kept.append(ch)
        elif ch in " \t\n-_/\\:.":
            kept.append("-")
    out = re.sub(r"-{2,}", "-", "".join(kept)).strip("-")
    return out[:MAX].strip("-") or "video"


def stem(p, folder: str = "") -> str:
    """The name this project's files share.

    With a folder, a title already used by a different project gets the id appended. Without one the
    plain title slug is returned, which is what a caller that only wants to display the name needs."""
    base = slug(getattr(p, "title", "") or getattr(p, "idea", ""))
    if not folder:
        return base
    mine = os.path.join(folder, base + ".json")
    if os.path.exists(mine):
        try:
            with open(mine, encoding="utf-8") as f:
                if json.load(f).get("id") == getattr(p, "id", ""):
                    return base
        except (OSError, ValueError):
            pass
        return f"{base}-{getattr(p, 'id', '')}"
    return base


def project_file(p, folder: str) -> str:
    return os.path.join(folder, stem(p, folder) + ".json")


def video_file(p, folder: str, aspect: str = "") -> str:
    s = stem(p, folder)
    if aspect and aspect != getattr(p, "aspect", ""):
        return os.path.join(folder, f"{s}.{aspect.replace(':', 'x')}.mp4")
    return os.path.join(folder, s + ".mp4")


def scene_audio(p, folder: str, i: int) -> str:
    return os.path.join(folder, f"{stem(p, folder)}_scene{i}.wav")


def poster_file(p, folder: str) -> str:
    return os.path.join(folder, stem(p, folder) + ".poster.jpg")


def export_dir(p, folder: str) -> str:
    return os.path.join(folder, stem(p, folder) + "_export")


def save_project(p, folder: str) -> str:
    """Save the project under its title, and remove any other file holding this same project.

    A project can be on disk twice after the naming change: once under its old id and once under its
    title. Two files with one id are two rows in the list, so saving clears the others."""
    path = project_file(p, folder)
    p.save(path)
    atomic.sweep_dir(folder)       # a killed render's part file is cleared here rather than on a timer
    for other in os.listdir(folder) if os.path.isdir(folder) else []:
        if not other.endswith(".json"):
            continue
        f = os.path.join(folder, other)
        if os.path.abspath(f) == os.path.abspath(path):
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                if json.load(fh).get("id") == getattr(p, "id", ""):
                    os.remove(f)
        except (OSError, ValueError):
            pass
    return path
