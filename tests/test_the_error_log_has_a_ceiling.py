"""The error log has a ceiling, and reaching it never loses the older half.

Measured 2026-12-17: the app's log had grown to 2.2 MB in a few weeks of use and nothing in the code would
ever have stopped it. An append-only file with no ceiling is a slow defect: every open gets slower, every
copy of the file costs more, and the failure a person is looking for sits under months of history. The answer
is not to truncate - that throws away the evidence - but to roll the file aside once and start a fresh one,
keeping exactly one previous file.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import config, errors   # noqa: E402


def _home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(config, "HOME", str(home))
    return home


def test_a_log_at_the_ceiling_is_rolled_aside_and_a_fresh_one_started(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    monkeypatch.setattr(errors, "LOG_MAX_BYTES", 200)
    old = "x" * 300 + "\n"
    (home / "errors.log").write_text(old, encoding="utf-8")

    errors.log_error(RuntimeError("the newest failure"), "test")

    rolled = (home / "errors.1.log").read_text(encoding="utf-8")
    fresh = (home / "errors.log").read_text(encoding="utf-8")
    assert old in rolled, "the older half was thrown away instead of rolled aside"
    assert "the newest failure" in fresh, "the new failure did not land in the fresh file"
    assert len(fresh) < 200, f"the fresh file was not fresh: {len(fresh)} bytes"


def test_the_previous_rolled_file_is_replaced_not_piled_up(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    monkeypatch.setattr(errors, "LOG_MAX_BYTES", 100)
    (home / "errors.log").write_text("a" * 150, encoding="utf-8")
    (home / "errors.1.log").write_text("an older generation\n", encoding="utf-8")

    errors.log_error(RuntimeError("newer"), "test")

    files = sorted(p.name for p in home.iterdir())
    assert files == ["errors.1.log", "errors.log"], f"the roll piled up files: {files}"
    assert "an older generation" not in (home / "errors.1.log").read_text(encoding="utf-8")


def test_a_roll_that_cannot_happen_never_turns_one_failure_into_two(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    monkeypatch.setattr(errors, "LOG_MAX_BYTES", 10)
    (home / "errors.log").write_text("y" * 50, encoding="utf-8")
    import os as _os
    monkeypatch.setattr(_os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("busy")))
    where = errors.log_error(RuntimeError("still has to log"), "test")   # must not raise
    assert where, "the log gave up entirely because the roll failed"
