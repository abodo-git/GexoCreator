"""A save lands even where the file system refuses to flush a handle.

Measured 2026-12-19 on the Windows CI runner (run 50474377598, step "the second line of run.bat, with a demo
render"): the first project save died with

    File "gexocreator\\core\\atomic.py", line 32, in _sync
      os.fsync(fd)
    OSError: [Errno 9] Bad file descriptor

atomic._sync opened the file read-only and called os.fsync on it; Windows refuses to flush a read-only handle,
so the app could not save a project at all on the platform it is being released for. Linux never showed it,
because fsync on a read-only handle is allowed there.

Durability is worth asking for and not worth dying for: the rename that puts the file in place is what makes the
save atomic, and fsync is the belt over it. A file system that says it cannot flush gets a save that is not
flushed - and the caller is told, rather than the run being killed mid-script.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import atomic                      # noqa: E402


def test_a_flush_that_the_file_system_refuses_does_not_lose_the_file(tmp_path, monkeypatch):
    def refuse(fd):
        raise OSError(9, "Bad file descriptor")
    monkeypatch.setattr(os, "fsync", refuse)
    target = tmp_path / "record.json"
    atomic.write_json(str(target), {"ok": True})
    assert json.load(open(target, encoding="utf-8")) == {"ok": True}


def test_the_refusal_is_reported_rather_than_swallowed(tmp_path, monkeypatch, caplog):
    def refuse(fd):
        raise OSError(9, "Bad file descriptor")
    monkeypatch.setattr(os, "fsync", refuse)
    with caplog.at_level("WARNING"):
        atomic.write_json(str(tmp_path / "record2.json"), {"ok": True})
    assert any("flush" in r.message.lower() or "fsync" in r.message.lower() for r in caplog.records), \
        [r.message for r in caplog.records]
