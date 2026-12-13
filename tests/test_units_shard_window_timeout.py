"""A shard is given the window, not the cap.

Measured 2026-12-12 22:01 (log /tmp/u1004.log): the last shard of a window overran its measurement (53.1s
against 34.0s measured), the next shard was correctly deferred, and then the accounting and verdict printing
ran past the 112s kill. The run lost its verdict line and the window was recorded as killed - "the last
units window ... killed by signal 15, which is the window's timeout - NOT RUN". The deferral rule protects
the START of a shard; nothing protected the window after it, because the shard's timeout was still the cap
(shard_timeout) while the allowance the window could really give was smaller. A step may not outlive its
window, and the shard's own timeout is the step.

Pinned here: the timeout handed to a shard is the allowance the window can cover, so the shard's own timeout
fires inside the window, its result is recorded ("did not fit ... split"), and the summary always prints.
"""
import importlib.util
import json
import os
import subprocess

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
    key = u._tree_key()
    fast, big = "tests/test_fast.py", "tests/test_big.py"
    state = {
        "durations": {fast: {"seconds": 3.0, "hash": u._hash(fast)},
                      big: {"seconds": 5.0, "hash": u._hash(big)}},
        "collected": {fast: {"hash": u._hash(fast), "n": 1}, big: {"hash": u._hash(big), "n": 1}},
        "preflight": {"key": key, "at": "2026-12-13T00:00:00", "seconds": 0.1},
        "groups": [[fast], [big]], "groups_head": key, "partition_from_guesses": False,
        "shards": {}, "split": {}, "head": key,
    }
    os.makedirs(str(root / ".units-state"), exist_ok=True)
    with open(str(root / ".units-state" / f"{key}.json"), "w", encoding="utf-8") as f:
        json.dump(state, f)
    return key, fast, big


def test_a_shard_is_given_the_time_the_window_has_and_not_the_cap(tmp_path, monkeypatch, capsys):
    u = runner()
    root = _repo(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "STATE_DIR", ".units-state")
    # the registrations file is the repo's own, and these tests fabricate a complete pass: left alone, a
    # unit-test id registered in tests/known_reds.json makes them go red for a stale registration that has
    # nothing to do with what they measure. Measured 2026-12-13: one temporary entry took all three down.
    monkeypatch.setattr(u, "KNOWN_REDS", str(tmp_path / "no_registrations.json"))
    key, fast, big = _seed(u, root)

    given = []

    def records_its_timeout(group, timeout):
        given.append((list(group), timeout))
        return _passing(3.0)

    monkeypatch.setattr(u, "_run", records_its_timeout)
    # a 60s window: 20s of it is held back for the summary, so a shard may be given 38s - not the 45s cap
    rc = u.main(["units.py", "run", "--window", "60", "--budget", "60", "--allow-dirty"])
    out = capsys.readouterr().out

    assert given, f"no shard was given a timeout at all: {out[-2000:]}"
    window, reserve, cleanup = 60.0, 20.0, u.WINDOW_CLEANUP
    most = window - reserve - cleanup
    for group, timeout in given:
        assert timeout <= most, (f"{group} was given {timeout}s in a {window:.0f}s window that can hold "
                                 f"{most:.0f}s - the shard can outlive the window and the summary dies with it")
    assert "NOT a full pass" in out or "the whole suite" in out, f"no verdict line: {out[-2000:]}"
    assert rc in (0, 2), f"unexpected rc={rc}: {out[-2000:]}"
