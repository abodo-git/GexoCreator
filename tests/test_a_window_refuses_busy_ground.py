"""A window refuses to start on ground another live window is still standing on.

Measured 2026-12-14, on the real units gate: a bash call was killed at its own command cap while the runner
inside it was still working. The runner kept going as an orphan, the next window started on the same state
file, and the two of them ran shard 1/8.1 at the same time (log lines 31-32 against 43-44) and recorded each
other as "the last units window started ...: still running as pid ... - NOT RUN". Four windows produced no
shards, and every result after them had to be read with doubt.

The runner could already SEE the collision - it prints the NOT RUN line before doing anything. Seeing is not
refusing: it started anyway. The fix is that a window that finds a live foreign window in the record stops
before it writes anything, and the exit path of a refused window does not clear the record it does not own.
"""
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _live_pid():
    """A real process that is alive and is not this one."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    return p


def _state_file(mod, tmp_path, pid, started="2026-12-14T12:45:58"):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"window": {"kind": "units", "tree": "tree-x", "started_at": started,
                                           "pid": pid}, "durations": {}}))
    mod.STATE = str(path)
    return path


def test_a_window_does_not_start_while_another_is_alive(tmp_path):
    mod = runner()
    proc = _live_pid()
    try:
        path = _state_file(mod, tmp_path, proc.pid)
        state = mod._load()
        started = mod._window_begin(state, "units", "tree-x")
        assert started is False, (
            "the window started on top of a live one; the record said so and the runner only printed it")
        after = json.loads(path.read_text())
        assert after["window"]["pid"] == proc.pid, "the refused window overwrote the running window's record"
    finally:
        proc.kill()
        proc.wait()


def test_a_refused_window_does_not_erase_the_running_window_record(tmp_path):
    """atexit runs on every exit path, including the refusal - and it used to pop whatever it found."""
    mod = runner()
    proc = _live_pid()
    try:
        path = _state_file(mod, tmp_path, proc.pid)
        mod._window_end()
        after = json.loads(path.read_text())
        assert after.get("window", {}).get("pid") == proc.pid, (
            "the refused window cleared the live window's record on its way out, so the next reader sees "
            "no window at all")
    finally:
        proc.kill()
        proc.wait()


def test_a_window_starts_when_the_recorded_process_is_gone(tmp_path):
    """The guard cannot become a lock that outlives the process it was protecting."""
    mod = runner()
    _state_file(mod, tmp_path, 999999)
    state = mod._load()
    assert mod._window_begin(state, "units", "tree-x") is True
    assert json.loads(open(mod.STATE).read())["window"]["pid"] == os.getpid()


def test_a_window_starts_on_a_record_left_by_itself(tmp_path):
    """A rerun in the same process is not a collision."""
    mod = runner()
    _state_file(mod, tmp_path, os.getpid())
    state = mod._load()
    assert mod._window_begin(state, "units", "tree-x") is True
