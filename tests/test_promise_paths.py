"""Every path that reads the same promise has to say the same true thing.

Three defects landed on this seam in a row: dbefe19 (the queue stored a wall clock with no zone), 42ed4e9 (a
pack with no video looked like a pack on the export screen), f3bf1d8 (the scheduled path threw the pack's own
warning away and told him to post it). Two of the three were the same fix not reaching a SIBLING path - the
screen learned the truth, the timer did not.

So this file asks the question as a check rather than a review. The promise is one thing: does this pack have
something to post? Four paths read it and tell a person:
  publish()          the pack's own account of itself (checks, kind "video")
  spec_warnings()    the words the export screen shows
  scheduler.run_due  the queue record and what the ticker says at fire time
  reminder_ics()     the calendar reminder that tells him what to do when it rings
Each is asserted for one broken pack and one healthy pack, by MEANING: does it tell the person there is
nothing to post (broken) / nothing about a missing video (healthy). Not by exact string - the screen and the
timer run at different times with different context and may word it differently, and a test that pins wording
would fail on a copy edit while missing a path that says nothing at all.

The last test derives the list of paths from the source instead of trusting the list above: a fourth path
added tomorrow fails that test until someone classifies it, which is the point - a hand-written list of places
to check ages into a false green.
"""
import ast
import datetime
import os

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import export, manager, scheduler

# what "there is nothing to post" has to mean to a reader, in the words each path can actually use
NOTHING_TO_POST = ("nothing to post", "no video", "has nothing")


def _project(tmp_path, with_video: bool):
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    video = tmp_path / "video.mp4"
    if with_video:
        video.write_bytes(b"\x00" * 64)
    return Project(title="Project", lang="en", aspect="9:16", video_path=str(video), caption_text="text")


def _says_nothing_to_post(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in NOTHING_TO_POST)


def test_publish_says_a_broken_pack_has_nothing_to_post(tmp_path):
    p = _project(tmp_path, with_video=False)
    r = manager.publish(p, "telegram", str(tmp_path / "out"))
    assert r["status"] == "exported"
    assert any(c.get("kind") == "video" for c in r["checks"]), r


def test_the_export_words_say_a_broken_pack_has_nothing_to_post(tmp_path):
    p = _project(tmp_path, with_video=False)
    assert _says_nothing_to_post(" ".join(export.spec_warnings(p, "telegram", 0.0)))


def test_the_queue_record_says_a_broken_pack_has_nothing_to_post(tmp_path):
    p = _project(tmp_path, with_video=False)
    path = str(tmp_path / "p.json")
    p.save(path)
    when = datetime.datetime.now() + datetime.timedelta(seconds=1)
    scheduler.add(path, "telegram", when, title="Project")
    done = scheduler.run_due(str(tmp_path / "out"), now=when + datetime.timedelta(minutes=1))
    assert done and done[0]["happened"] == "reminded_incomplete", done
    assert any(c.get("kind") == "video" for c in done[0]["checks"]), done[0]


def test_the_calendar_reminder_does_not_tell_him_to_upload_a_video_that_is_not_there(tmp_path):
    """The reminder rings at the time he promised to post. For a pack with no video it has to say so, not
    'upload the video'."""
    p = _project(tmp_path, with_video=False)
    when = datetime.datetime.now()
    text = export.reminder_ics(p, "telegram", when)
    assert _says_nothing_to_post(text), (
        f"the reminder for a pack with no video says the pack is ready: {text!r}")


def test_every_path_stays_quiet_about_a_video_that_is_there(tmp_path):
    """The guard beside the four above: a healthy pack must not be told it is missing something, or the whole
    check could pass by making everything say 'incomplete'."""
    p = _project(tmp_path, with_video=True)
    r = manager.publish(p, "telegram", str(tmp_path / "out"))
    assert not [c for c in r["checks"] if c.get("kind") == "video"], r
    assert not _says_nothing_to_post(" ".join(export.spec_warnings(p, "telegram", 0.0)))
    assert not _says_nothing_to_post(export.reminder_ics(p, "telegram", datetime.datetime.now()))
    path = str(tmp_path / "p2.json")
    p.save(path)
    when = datetime.datetime.now() + datetime.timedelta(seconds=1)
    scheduler.add(path, "telegram", when, title="Project")
    done = scheduler.run_due(str(tmp_path / "out2"), now=when + datetime.timedelta(minutes=1))
    assert done[0]["happened"] == "reminded", done[0]


# ---- the list of paths, derived rather than remembered
TOKENS = ("spec_checks", "spec_warnings", "reminder_ics", '"checks"', "'checks'", "happened",
          "reminded_incomplete")
# every place that reads the promise today, and what it is. A new one fails the derivation test below until
# it is classified here - and classified means the four tests above were extended to cover it.
CLASSIFIED = {
    ("gexocreator/publish/export.py", "spec_checks"): "computes the promise",
    ("gexocreator/publish/export.py", "spec_warnings"): "words it (tested above)",
    ("gexocreator/publish/export.py", "reminder_ics"): "the calendar reminder (tested above)",
    ("gexocreator/publish/manager.py", "publish"): "returns it (tested above)",
    ("gexocreator/publish/scheduler.py", "run_due"): "records it (tested above)",
    ("gexocreator/publish/scheduler.py", "add"): "writes the item's promise and its empty verdict",
    ("gexocreator/ui/app.py", "ticker"): "says it when the timer fires (worded in both languages, mapped)",
    ("gexocreator/ui/app.py", "act"): "the export button: publishes, then shows the checks as warnings",
    ("gexocreator/ui/app.py", "publish_view"): "the export screen itself (mapped by kind)",
    ("gexocreator/publish/export.py", "export_pack"): "writes it into spec.json, the pack's own record",
    ("gexocreator/publish/export.py", "save_reminder"): "writes the reminder file (tested through reminder_ics)",
    ("gexocreator/ui/app.py", "main"): "the ticker is nested in it, and its references land here too",
    ("gexocreator/ui/app.py", "ticker_says"): "picks the sentence the timer says (asserted in "
                                              "test_scheduled_export_missing_video.py)",
}


NAMES = {"spec_checks", "spec_warnings", "reminder_ics", "pack_video"}
STRINGS = {"checks", "happened"}
VERDICTS = {"reminded", "reminded_incomplete"}


def _mentions(node, src):
    """Whether this function really reads the promise: a call to one of the three, or a literal that only
    exists to carry the answer. Matching the raw text would catch the word "happened" in a comment about
    something else - the first draft did, and it classified eleven innocent functions."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            name = getattr(fn, "id", None) or getattr(fn, "attr", None)
            if name in NAMES:
                return True
            if name == "get":          # r.get("checks") reads the promise too
                for a in sub.args[:1]:
                    if isinstance(a, ast.Constant) and a.value in STRINGS:
                        return True
        if isinstance(sub, ast.Subscript) and isinstance(sub.slice, ast.Constant):
            if sub.slice.value in STRINGS:
                return True
        if isinstance(sub, ast.Dict):
            for k in sub.keys:
                if isinstance(k, ast.Constant) and k.value in STRINGS:
                    return True
        if isinstance(sub, ast.Compare):
            for comp in [sub.left, *sub.comparators]:
                if isinstance(comp, ast.Constant) and comp.value in VERDICTS:
                    return True
    return False


def _sites():
    """Every function in the package that reads the promise, read from the source."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = set()
    for dirpath, _dirs, files in os.walk(os.path.join(root, "gexocreator")):
        if "__pycache__" in dirpath:
            continue
        for name in files:
            if not name.endswith(".py"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            path = os.path.join(dirpath, name)
            src = open(path, encoding="utf-8").read()
            for node in ast.walk(ast.parse(src)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _mentions(node, src):
                    found.add((rel, node.name))
    return found


def test_the_list_of_paths_is_derived_from_the_source_not_remembered():
    sites = _sites()
    new = sorted(s for s in sites if s not in CLASSIFIED)
    assert not new, (
        "a function that reads the promise is not classified: " + repr(new) + " - add it to CLASSIFIED and, "
        "if it tells a person anything, assert it in the four tests above for a broken pack and a healthy one")
    gone = sorted(s for s in CLASSIFIED if s not in sites)
    assert not gone, f"classified but no longer reads the promise: {gone} - the list is stale"
