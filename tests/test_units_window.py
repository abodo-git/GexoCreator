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
    """The subject here is the count inside a part, so the file holds exactly the three tests the parts
    name: a file that collected six and had three of them in parts is the stale-split case, not this one."""
    a = ["tests/test_example.py::test_one", "tests/test_example.py::test_two"]
    b = ["tests/test_example.py::test_three"]
    monkeypatch.setattr(units, "_collected", lambda state, path: 3)
    monkeypatch.setattr(units, "_nodes", lambda path: list(a + b))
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


def _five_ids(monkeypatch):
    ids = [f"{FILE}::test_{i}" for i in range(1, 6)]
    monkeypatch.setattr(units, "_nodes", lambda path: list(ids))
    return ids


def test_a_split_that_no_longer_covers_the_file_is_not_green(monkeypatch):
    """A part list is a list of test ids, and the file keeps growing.

    Tonight a fifth test was added to a file already split into parts. Every part ran green, the file's own
    count was never consulted, and the shard was reported green with one test of five never run - the whole
    suite's count came up 123 of 124. A split is only usable while it still names every test the file holds.
    """
    ids = _five_ids(monkeypatch)
    stale = [ids[0:2], ids[2:4]]                      # the fifth test is in no part
    st = _state({}, [FILE], kids=stale)
    for kid in stale:
        st["shards"]["h"][units._key(kid)] = {"returncode": 0, "passed": len(kid), "failed": 0,
                                              "skipped": 0, "expected": len(kid)}
    assert units._group_green(st, "h", [FILE]) is False, \
        "a shard went green while one of its file's tests was in no part"

    current = [ids[0:2], ids[2:5]]
    st = _state({}, [FILE], kids=current)
    for kid in current:
        st["shards"]["h"][units._key(kid)] = {"returncode": 0, "passed": len(kid), "failed": 0,
                                              "skipped": 0, "expected": len(kid)}
    assert units._group_green(st, "h", [FILE]) is True


def test_a_split_is_current_only_when_it_names_exactly_the_files_tests(monkeypatch):
    ids = _five_ids(monkeypatch)
    assert units._split_covers(_state({}, [FILE]), [FILE], [ids[0:2], ids[2:5]]) is True
    assert units._split_covers(_state({}, [FILE]), [FILE], [ids[0:2], ids[2:4]]) is False        # one test unassigned
    assert units._split_covers(_state({}, [FILE]), [FILE], [ids[0:3], ids[2:5]]) is False        # one test in two parts
    other = "tests/test_other.py"
    assert units._split_covers(_state({}, [FILE]), [FILE, other], [[FILE], [other]]) is True     # halves of files, not ids
