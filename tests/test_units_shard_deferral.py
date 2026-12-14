"""A deferred shard is not a pass, and it runs in a fresh window - driven through the real loop.

The rule itself is pinned in test_units_shard_late_start.py. This file proves the three things that rule is
for, through main()'s own shard loop rather than the function it calls: a shard is deferred when the window
cannot cover it, a deferral records nothing and the run ends "NOT a full pass" with rc=2, and the same shard
runs when a later window has the room. Only the subprocess is faked - the loop, the state, the exit code and
the printed lines are the runner's own.

Why a fake and not a slow test file: the defect is about the window, so the window has to be small, and a
real file slow enough to overrun it would take the test's own window to reproduce.
"""
import pytest
import importlib.util
import json
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FAST = '''
def test_it_passes():
    assert True
'''

BIG = '''
def test_also_passes():
    assert True
'''


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _repo(tmp_path):
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_fast.py").write_text(FAST, encoding="utf-8")
    (root / "tests" / "test_big.py").write_text(BIG, encoding="utf-8")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True,
                       env=dict(os.environ, **env))
    return root


def _passing(seconds, passed=1):
    return {"passed": passed, "failed": 0, "skipped": 0, "seconds": float(seconds), "returncode": 0,
            "per_file": {}, "boots": 0, "last": f"{passed} passed in {seconds}s"}


def _seed(u, root):
    """The state a previous window would have left: measured, collected, preflighted, and a plan."""
    key = u._tree_key()
    fast, big = "tests/test_fast.py", "tests/test_big.py"
    state = {
        "durations": {fast: {"seconds": 3.0, "hash": u._hash(fast)},
                      big: {"seconds": 30.0, "hash": u._hash(big)}},
        "collected": {fast: {"hash": u._hash(fast), "n": 1}, big: {"hash": u._hash(big), "n": 1}},
        "preflight": {"key": key, "at": "2026-12-12T00:00:00", "seconds": 0.1},
        "groups": [[fast], [big]], "groups_head": key, "partition_from_guesses": False,
        "shards": {}, "split": {}, "head": key,
    }
    os.makedirs(str(root / ".units-state"), exist_ok=True)
    with open(str(root / ".units-state" / f"{key}.json"), "w", encoding="utf-8") as f:
        json.dump(state, f)
    return key, fast, big


def _state(root, key):
    with open(str(root / ".units-state" / f"{key}.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.slow          # 12.1s and 30.1s of real waiting; see the preflight note in tools/units.py
def test_a_deferred_shard_is_not_recorded_as_a_pass_and_runs_in_a_fresh_window(tmp_path, monkeypatch, capsys):
    u = runner()
    root = _repo(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "STATE_DIR", ".units-state")
    # the registrations file is the repo's own, and these tests fabricate a complete pass: left alone, a
    # unit-test id registered in tests/known_reds.json makes them go red for a stale registration that has
    # nothing to do with what they measure. Measured 2026-12-13: one temporary entry took all three down.
    monkeypatch.setattr(u, "KNOWN_REDS", str(tmp_path / "no_registrations.json"))
    key, fast, big = _seed(u, root)

    def slow_first_window(group, timeout):
        if group == [fast]:
            time.sleep(12)          # what the first shard really cost, inside a 60s window
            return _passing(3.0)
        return _passing(1.0)

    monkeypatch.setattr(u, "_run", slow_first_window)
    rc = u.main(["units.py", "run", "--window", "60", "--budget", "90", "--allow-dirty"])
    out = capsys.readouterr().out

    assert "deferred to a fresh window" in out, out[-3000:]
    assert "it needs 30.0s" in out, f"the deferral has to name what the shard needs: {out[-3000:]}"
    assert "NOT RUN, not a pass" in out, out[-3000:]
    assert "NOT a full pass" in out, out[-3000:]
    assert rc == 2, f"a deferral ended the run with rc={rc}: a deferral is not a pass"

    state = _state(root, key)
    recorded = state["shards"].get(key, {})
    assert u._key([fast]) in recorded, "the shard that ran has to be recorded"
    assert u._key([big]) not in recorded, "the deferred shard was recorded - a deferral must leave no result"
    assert u._key([big]) not in (state.get("split") or {}), "a deferral is not a split either"

    # the same shard, in a window with the room for it
    def fresh_window(group, timeout):
        return _passing(30.0 if group == [big] else 3.0)

    monkeypatch.setattr(u, "_run", fresh_window)
    rc = u.main(["units.py", "run", "--window", "108", "--budget", "60", "--allow-dirty"])
    out = capsys.readouterr().out

    assert "deferred" not in out, f"the shard was deferred again in a window that had the room: {out[-3000:]}"
    assert rc == 0, f"the deferred shard did not close the gate on a fresh window: rc={rc}\n{out[-3000:]}"
    state = _state(root, key)
    assert u._key([big]) in state["shards"].get(key, {}), "the shard never recorded its result in the fresh window"
    assert "2 passed, 0 failed" in out or "the whole suite" in out, out[-2000:]


@pytest.mark.slow          # 12.1s and 30.1s of real waiting; see the preflight note in tools/units.py
def test_a_green_shard_is_skipped_and_never_deferred(tmp_path, monkeypatch, capsys):
    """A finished shard whose cost sits above what a window has left must not hold the gate behind itself.

    Measured 2026-12-12 22:07 (log /tmp/u1007.log): shard 4 was green and needed 89.8s, and the deferral
    rule deferred it from the top of every window - "4 of 8 green", nothing run, 95ms, forever. The gate
    could never close. A shard that is already done is skipped before the window is asked anything.

    The window here is spent by the shard in front, so what is left cannot hold the finished one: without the
    skip the run ends rc=2 on a deferral of work that is already recorded.
    """
    u = runner()
    root = _repo(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "STATE_DIR", ".units-state")
    # the registrations file is the repo's own, and these tests fabricate a complete pass: left alone, a
    # unit-test id registered in tests/known_reds.json makes them go red for a stale registration that has
    # nothing to do with what they measure. Measured 2026-12-13: one temporary entry took all three down.
    monkeypatch.setattr(u, "KNOWN_REDS", str(tmp_path / "no_registrations.json"))
    key, fast, big = _seed(u, root)
    monkeypatch.setattr(u, "_run", lambda group, timeout: _passing(3.0 if group == [fast] else 30.0))
    assert u.main(["units.py", "run", "--window", "108", "--budget", "60", "--allow-dirty"]) == 0
    capsys.readouterr()

    # the big shard stays green; the fast one is un-recorded again, and in this window it spends the clock
    state = _state(root, key)
    state["shards"][key].pop(u._key([fast]))
    # a real measurement, not the share the first run wrote: nothing is re-measured in this window, so the
    # fake's clock is spent by the shard and not by a measurement of it
    state["durations"][fast] = {"seconds": 3.0, "hash": u._hash(fast)}
    with open(str(root / ".units-state" / f"{key}.json"), "w", encoding="utf-8") as f:
        json.dump(state, f)

    def spends_the_window(group, timeout):
        if group == [fast]:
            time.sleep(30)
        return _passing(3.0 if group == [fast] else 30.0)

    monkeypatch.setattr(u, "_run", spends_the_window)
    rc = u.main(["units.py", "run", "--window", "70", "--budget", "60", "--allow-dirty"])
    out = capsys.readouterr().out
    assert "deferred" not in out, f"a green shard was deferred instead of skipped: {out[-2000:]}"
    assert rc == 0, f"a finished gate ended rc={rc}: {out[-2000:]}"
