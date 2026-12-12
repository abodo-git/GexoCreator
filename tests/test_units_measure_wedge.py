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
import shutil
import subprocess
import sys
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


QUICK = """
def test_it_is_quick():
    assert True
"""


@pytest.mark.slow
def test_a_named_file_is_measured_again_in_a_window_of_its_own(tmp_path, monkeypatch, capsys):
    """A file measured in the leftovers of a window was never given a fair try.

    The record it gets says "did not return in 20s" as if that were a fact about the file. Naming it clears
    that record and measures it again, alone and first, with a whole window in front of it - and only what
    happens there decides. This is the alternative to a blanket "killed N times" rule.

    The placeholder is seeded in the state file rather than produced by a slow first window: that is the
    exact record the runner writes when a file does not return, and producing it by waiting costs two windows
    and ~45s of every gate - a guard that slow would be its own defect.
    """
    u = runner()
    root = _fixture(tmp_path, name="test_quick.py")
    open(os.path.join(root, "tests", "test_quick.py"), "w", encoding="utf-8").write(QUICK)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=dict(os.environ, **env))
    monkeypatch.setattr(u, "ROOT", root)
    rel = "tests/test_quick.py"
    key = u._tree_key()
    path = u._state_path(key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"durations": {rel: {"seconds": 95.0, "hash": u._hash(os.path.join(root, rel)), "heavy": True,
                                       "placeholder": True, "unmeasurable": True, "measured_limit": 20,
                                       "key_parts": []}},
                   "shards": {}, "head": key}, f)

    # a short window: the file is cleared, named, and measured in the time that window really has
    rc = u.main(["units.py", "run", "--window", "45", "--budget", "60", "--remeasure", rel, "--allow-dirty"])
    out = capsys.readouterr().out
    assert "cleared - it is measured again in a window of its own" in out, out[-800:]
    assert "measure: test_quick.py starting" in out, out[-800:]
    with open(path, encoding="utf-8") as f:
        rec = json.load(f)["durations"][rel]
    assert rec["seconds"] < 5, f"the seeded 95s placeholder stood after the file was named: {rec}"
    assert rc in (0, 2), rc


SLOW_PREFLIGHT = '''
import time

def test_the_runners_own_tests_take_a_while():
    time.sleep(20)
'''

SHARD_WORK = '''
import time

def test_a_shard_that_needs_the_whole_window():
    time.sleep(30)
'''


@pytest.mark.slow
def test_a_shard_is_sized_for_the_window_that_is_left_after_preflight(tmp_path):
    """Measured 2026-12-12 at 08:02-08:06: three browser windows in a row built a 21-shard plan and died NOT
    RUN with no shard line at all, because a 93s shard cannot finish inside the 88s a 108s window has left
    after a 20s preflight. The window goes first, the shard's work is thrown away, and the next window tries
    the same shard again - the measurement wedge, one layer down.

    Driven the way it happens: the runner is a real process with a real window, killed by its own timeout.
    """
    u = runner()
    root = _fixture(tmp_path, name="test_work.py")
    open(os.path.join(root, "tests", "test_work.py"), "w", encoding="utf-8").write(SHARD_WORK)
    open(os.path.join(root, "tests", "test_units_slow.py"), "w", encoding="utf-8").write(SLOW_PREFLIGHT)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=dict(os.environ, **env))
    # the runner finds its tree from its own path, so the copy lives in the fixture: same file, its own root
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "tools", "units.py"), os.path.join(root, "tools", "units.py"))
    # already measured, so this window goes straight to the plan - the wedge was in the SHARD sizing
    u.ROOT = root
    key = u._tree_key()
    path = u._state_path(key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"durations": {"tests/test_work.py": {"seconds": 30.0,
                                                        "hash": u._hash(os.path.join(root, "tests", "test_work.py"))},
                                 "tests/test_units_slow.py": {"seconds": 20.0,
                                                              "hash": u._hash(os.path.join(root, "tests", "test_units_slow.py"))}},
                   "shards": {}, "head": key}, f)
    # a 50s window: preflight takes 20 of it, so a shard may have 15s at most if the window is to survive
    try:
        out = subprocess.run([sys.executable, os.path.join(root, "tools", "units.py"), "run", "--window", "50",
                              "--budget", "100", "--allow-dirty"],
                             cwd=root, capture_output=True, text=True, timeout=50).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    assert "shard 1/" in out or "did not fit" in out, (
        "the window died without ever naming a shard: the shard timeout was sized for the whole window, not "
        f"for what preflight left of it. Output was: {out[-900:]}")


SLOW_25 = '''
import time

def test_a_file_no_ordinary_window_can_hold():
    time.sleep(25)
'''


@pytest.mark.slow
def test_a_measurement_only_window_can_measure_what_a_shard_window_cannot(tmp_path, monkeypatch, capsys):
    """Five browser files stopped being measurable at all: 95s each, against a window that holds a 20s
    preflight and a 20s reserve for the shards that follow. A measurement-only window measures, holds back
    less because no shard follows, and runs no shard - so a shard run cannot borrow it either.
    """
    u = runner()
    root = _fixture(tmp_path, name="test_slow.py")
    open(os.path.join(root, "tests", "test_slow.py"), "w", encoding="utf-8").write(SLOW_25)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=dict(os.environ, **env))
    monkeypatch.setattr(u, "ROOT", root)

    # 40s window: an ordinary window gives this 25s file 20s and calls it unmeasurable
    rc = u.main(["units.py", "run", "--window", "40", "--budget", "60", "--allow-dirty"])
    out = capsys.readouterr().out
    assert "did not return in 20s" in out, out[-600:]

    # the same file in a measurement-only window of the same size: 32s of it, and it fits
    u.main(["units.py", "run", "--window", "40", "--budget", "60", "--allow-dirty",
            "--remeasure", "tests/test_slow.py", "--measure-only"])
    out = capsys.readouterr().out
    assert "measurement-only window" in out, out[-800:]
    assert "measure: test_slow.py 2" in out and "did not return" not in out, out[-800:]
    assert "shard 1/" not in out and "shard(s) from" not in out, (
        f"a measurement window planned or ran a shard: {out[-800:]}")
    state_dir = os.path.join(root, ".units-state")
    state = json.load(open(os.path.join(state_dir, os.listdir(state_dir)[0]), encoding="utf-8"))
    rec = state["durations"]["tests/test_slow.py"]
    assert rec.get("unmeasurable") is not True and rec["seconds"] >= 24, rec


@pytest.mark.slow
def test_a_green_preflight_is_not_re_run_on_the_same_tree(tmp_path, monkeypatch, capsys):
    """The runner's own tests cost ~20s of every window and are part of the tree, so a green for this tree
    key is a green for these files. It is cached against the key, and a different tree runs it again."""
    u = runner()
    root = _fixture(tmp_path, name="test_units_self.py")
    open(os.path.join(root, "tests", "test_units_self.py"), "w", encoding="utf-8").write(
        "\ndef test_the_runners_own_test():\n    assert True\n")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=dict(os.environ, **env))
    monkeypatch.setattr(u, "ROOT", root)
    u.main(["units.py", "run", "--window", "40", "--budget", "1", "--allow-dirty"])
    out = capsys.readouterr().out
    assert "preflight: the runner's own tests ran and passed" in out, out[-600:]
    u.main(["units.py", "run", "--window", "40", "--budget", "1", "--allow-dirty"])
    out = capsys.readouterr().out
    assert "already checked on tree" in out, out[-600:]
    assert "the runner's own tests ran and passed" not in out, out[-600:]
