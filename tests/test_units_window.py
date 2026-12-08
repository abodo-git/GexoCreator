"""The runner may not call a shard green unless it ran the tests the shard holds.

A window that kills a shard mid-flight leaves no record, so that case was already honest. The case this
covers is quieter: a run that exits 0 having run fewer tests than the group holds - a part cut short, a
selection that matched less than it should - which used to be indistinguishable from a full shard. On the
suite's own numbers that is the difference between "61 passed" and a green.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("units_runner", os.path.join(ROOT, "tools", "units.py"))
units = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(units)

FILE = "tests/test_example.py"


def _state(rec, group, kids=None):
    st = {"shards": {"h": {units._key(group): rec}}, "split": {}, "durations": {}, "collected": {}}
    if kids:
        st["split"][units._key(group)] = kids
    return st


def _six_per_file(monkeypatch):
    monkeypatch.setattr(units, "_collected", lambda state, path: 6)


def test_a_shard_that_ran_fewer_tests_than_it_holds_is_not_green(monkeypatch):
    _six_per_file(monkeypatch)
    short = {"returncode": 0, "passed": 4, "failed": 0, "skipped": 0, "expected": 6}
    assert units._group_green(_state(short, [FILE]), "h", [FILE]) is False
    full = {"returncode": 0, "passed": 6, "failed": 0, "skipped": 0, "expected": 6}
    assert units._group_green(_state(full, [FILE]), "h", [FILE]) is True


def test_a_part_cut_short_keeps_the_whole_shard_from_green(monkeypatch):
    _six_per_file(monkeypatch)
    a = ["tests/test_example.py::test_one", "tests/test_example.py::test_two"]
    b = ["tests/test_example.py::test_three"]
    st = _state({}, [FILE], kids=[a, b])
    st["shards"]["h"][units._key(a)] = {"returncode": 0, "passed": 2, "failed": 0, "skipped": 0, "expected": 2}
    st["shards"]["h"][units._key(b)] = {"returncode": 0, "passed": 0, "failed": 0, "skipped": 0, "expected": 1}
    assert units._group_green(st, "h", [FILE]) is False
    st["shards"]["h"][units._key(b)] = {"returncode": 0, "passed": 1, "failed": 0, "skipped": 0, "expected": 1}
    assert units._group_green(st, "h", [FILE]) is True


def test_an_unverifiable_count_is_not_green(monkeypatch):
    """Collection that cannot say how many tests a file holds is a gap, not a pass."""
    monkeypatch.setattr(units, "_collected", lambda state, path: None)
    rec = {"returncode": 0, "passed": 6, "failed": 0, "skipped": 0}
    assert units._group_green(_state(rec, [FILE]), "h", [FILE]) is False


def test_the_shard_timeout_never_outlives_the_window():
    assert units._shard_timeout(60) == 45
    assert units._shard_timeout(88) == 73
    assert units._shard_timeout(1000) == units.SHARD_TIMEOUT      # never longer than the hard cap
    assert units._shard_timeout(20) == 20                         # and never so short it cannot start


def test_a_failing_run_is_never_green_whatever_the_count(monkeypatch):
    _six_per_file(monkeypatch)
    rec = {"returncode": 1, "passed": 6, "failed": 1, "skipped": 0, "expected": 6}
    assert units._group_green(_state(rec, [FILE]), "h", [FILE]) is False
