"""A measurement that will not return says so, instead of taking the window with it.

Measured 2026-12-11: three browser windows in a row (b654, b655, b656) passed preflight, started a
measurement and died at their own timeout with no "measure:" line and no record - logs kept in /tmp/b654-b656.log.

The defect was not a slow file. The measurement limit was a fixed 95s while the window was 112s and preflight
had already spent ~19s of it, so the run's own kill landed after the window's: the window went first and took
the record with it. Pinned here: a measurement may not outlive the window it runs in, the window names the
file and the limit it gave it, and a file that does not return inside that limit is recorded as "did not
return in Ns" with N - a measurement, not a skip.
"""
import importlib.util
import json
import os
import re
import subprocess
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SLOW = '''
import time

def test_a_file_too_slow_for_its_window():
    time.sleep(25)
'''


def _fixture(tmp_path, name="test_slow.py"):
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / name).write_text(SLOW, encoding="utf-8")
    return str(root)


@pytest.mark.slow
def test_the_window_names_the_file_and_the_limit_it_gave_it(tmp_path, monkeypatch, capsys):
    u = runner()
    root = _fixture(tmp_path)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                       env=dict(os.environ, **env))
    monkeypatch.setattr(u, "ROOT", root)
    monkeypatch.setattr(u, "STATE_DIR", ".units-state")
    started = time.time()
    rc = u.main(["units.py", "run", "--window", "40", "--budget", "60", "--allow-dirty"])
    took = time.time() - started
    out = capsys.readouterr().out
    assert "measure: test_slow.py starting (limit" in out, out[-2000:]
    assert "did not return in" in out, out[-2000:]
    assert "heavier than one window" not in out, "the old wording said what it guessed, not what it measured"
    # the defect's exact shape: the run's own kill has to land BEFORE the window's, or the window dies first
    # and takes the record with it. The window is 40s and 20s of it are held back for the summary, so a limit
    # of 20s is the most this run may be given.
    limit = float(out.split("starting (limit ")[1].split("s")[0])
    assert 0 < limit <= 20, f"a measurement was given {limit}s of a 40s window: {out[-800:]}"
    assert rc == 2, "a file still to be measured means no shard can be sized yet"
    import json
    state_files = [f for f in os.listdir(os.path.join(root, ".units-state"))]
    assert len(state_files) == 1, state_files
    with open(os.path.join(root, ".units-state", state_files[0]), encoding="utf-8") as f:
        state = json.load(f)
    rec = state["durations"]["tests/test_slow.py"]
    assert rec["unmeasurable"] is True, rec
    assert rec["measured_limit"] == limit, (f"the record has to carry the limit it was really given: {rec}")


SLOW25 = '''
import time

def test_a_file_that_needs_more_than_the_leftovers():
    time.sleep(25)
'''


@pytest.mark.slow
def test_a_named_file_is_measured_again_in_a_window_of_its_own(tmp_path, monkeypatch, capsys):
    """A file measured in the leftovers of a window was never given a fair try.

    The record it gets says "did not return in 20s" as if that were a fact about the file. Naming it clears
    that record and measures it again, alone and first, with a whole window in front of it - and only what
    happens there decides. This is the alternative to a blanket "killed N times" rule.
    """
    u = runner()
    root = _fixture(tmp_path)
    (root and open(os.path.join(root, "tests", "test_slow.py"), "w", encoding="utf-8").write(SLOW25))
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=dict(os.environ, **env))
    monkeypatch.setattr(u, "ROOT", root)

    # window 1: 20s of a 40s window is not enough for a 25s file, and the record says so with the number
    u.main(["units.py", "run", "--window", "40", "--budget", "60", "--allow-dirty"])
    state_dir = os.path.join(root, ".units-state")
    key_file = os.path.join(state_dir, os.listdir(state_dir)[0])
    rec = json.load(open(key_file, encoding="utf-8"))["durations"]["tests/test_slow.py"]
    assert rec["unmeasurable"] is True and rec["measured_limit"] <= 20, rec

    # window 2: the same file, named, with a whole window to itself
    capsys.readouterr()
    u.main(["units.py", "run", "--window", "60", "--budget", "100", "--remeasure", "tests/test_slow.py", "--allow-dirty"])
    out = capsys.readouterr().out
    assert "cleared - it is measured again in a window of its own" in out, out[-800:]
    assert "measure: test_slow.py 2" in out and "did not return" not in out, out[-1200:]
    assert re.search(r"measure: test_slow\.py 2[0-9]\.[0-9]s, 1 passed", out), out[-1200:]
