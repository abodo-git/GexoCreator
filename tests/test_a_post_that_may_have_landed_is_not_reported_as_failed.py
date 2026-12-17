"""A publisher that raises after the platform accepted must leave the row uncertain, not failed or exported.

`manager.publish` caught every exception from the platform publisher and treated it as a refusal: it exported a
pack and returned "exported", so the row told the person to post it by hand - and a post that was already public
got posted again. The scheduler's own catch-all wrote "failed", which invites the same second post.

The distinction that matters is typed, not textual: an AuthError (401/403) means nothing was posted and a pack is
right; anything else means the app cannot tell, and the only honest status is "uncertain" - may or may not have
gone out, check the account.
"""
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from gexocreator.core import config  # noqa: E402
from gexocreator.core.project import Project, Scene  # noqa: E402
from gexocreator.publish import manager, scheduler  # noqa: E402
from gexocreator.publish.http import AuthError  # noqa: E402

UNCERTAIN_EN = "a scheduled post may or may not have gone out - the app could not record the result, so check the account"


def _project(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    p = Project(title="T", video_path=str(v), caption_text="a caption", stage="video")
    p.scenes = [Scene(title="S", narration="n", duration=3.0)]
    return p


def _publisher(monkeypatch, raises):
    monkeypatch.setattr(manager, "creds_for", lambda pid: {"token": "t"})
    monkeypatch.setattr(manager, "spec_checks", lambda *a, **k: [])
    monkeypatch.setitem(manager.PUBLISHERS, "telegram", raises)


def test_a_publisher_that_raises_after_acceptance_does_not_read_as_failed_or_exported(tmp_path, monkeypatch):
    config.HOME = str(tmp_path / "h")

    def accepted_then_broke(project, creds):
        raise RuntimeError("the post went out, then reading the response failed")

    _publisher(monkeypatch, accepted_then_broke)
    r = manager.publish(_project(tmp_path), "telegram", str(tmp_path / "out"))
    assert r["status"] == "uncertain", f"the row would read {r['status']!r} for a post that may be public: {r}"


def test_the_row_the_person_sees_says_maybe_and_sends_them_to_the_account(tmp_path, monkeypatch):
    config.HOME = str(tmp_path / "h")

    def accepted_then_broke(project, creds):
        raise RuntimeError("the post went out, then reading the response failed")

    _publisher(monkeypatch, accepted_then_broke)
    seen = {}
    row = {"id": "q1", "platform": "telegram", "status": "pending",
           "when": (datetime.datetime.now() - datetime.timedelta(minutes=1)).isoformat(),
           "project": str(tmp_path / "p.json")}
    monkeypatch.setattr(scheduler, "load", lambda: [row])
    monkeypatch.setattr(scheduler, "_save", lambda items: seen.setdefault("items", items))
    monkeypatch.setattr(Project, "load", classmethod(lambda cls, path: _project(tmp_path)))
    scheduler.run_due(str(tmp_path / "out"))
    row = seen["items"][0]
    assert row["happened"] == "uncertain", row
    assert row["status"] != "failed", row


def test_a_refusal_of_the_credentials_still_exports_a_pack_and_marks_the_link(tmp_path, monkeypatch):
    """The honest path must survive the fix: a 401 means nothing was posted."""
    config.HOME = str(tmp_path / "h")
    rejected = []
    monkeypatch.setattr(manager, "mark_rejected", lambda pid: rejected.append(pid))

    def refused(project, creds):
        raise AuthError("HTTP 401: unauthorized", code=401)

    _publisher(monkeypatch, refused)
    r = manager.publish(_project(tmp_path), "telegram", str(tmp_path / "out"))
    assert r["status"] == "exported", r
    assert rejected == ["telegram"], "the refused token was not recorded as rejected"
