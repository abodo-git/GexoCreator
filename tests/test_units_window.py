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


def test_a_file_is_measured_for_at_least_as_long_as_a_shard_may_run():
    """Measured on the browser suite: five files took 83 to 95 seconds and every one split on every pass.

    The runner measured a file with an 80-second limit and ran a shard with a 95-second one, so a file
    between the two numbers could never be measured. It was recorded "heavy" at the shard cap, ran as a shard
    with no headroom at all, and split the first time the machine was a little slower - then the parts, each
    with its own Chrome boot, were what every later pass paid for. A measurement limit below the shard cap
    guarantees that for every file in between, so the two have to be the same number.
    """
    assert units.MEASURE_TIMEOUT >= units.SHARD_TIMEOUT, (
        f"a file is measured for {units.MEASURE_TIMEOUT}s but a shard may run for {units.SHARD_TIMEOUT}s: "
        f"a file that takes anything between them is recorded at the cap with 0s of headroom and splits "
        f"on the first slow cycle")


def test_the_healthy_line_leaves_room_for_the_chrome_boot():
    assert units.HEALTHY_SECONDS + 15 <= units.SHARD_TIMEOUT, (
        f"the healthy line is {units.HEALTHY_SECONDS}s and the shard cap {units.SHARD_TIMEOUT}s: a file at "
        f"the line has less than the 15s a Chrome boot needs")


def test_a_file_over_the_healthy_line_is_named_on_every_pass(tmp_path, monkeypatch):
    (tmp_path / "tests").mkdir()
    for name in ("test_slow.py", "test_quick.py"):
        (tmp_path / "tests" / name).write_text("")
    monkeypatch.setattr(units, "ROOT", str(tmp_path))
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    st = {"durations": {"tests/test_slow.py": {"seconds": 95.0, "hash": "h"},
                        "tests/test_quick.py": {"seconds": 50.0, "hash": "h"}}}
    assert [f for f, _, _ in units._heavy(st)] == ["tests/test_slow.py"]
    line = units._heavy_line(st)
    assert "test_slow.py 95s" in line, line
    assert "test_quick.py" not in line, line


def test_a_cost_above_the_cap_is_measured_again_even_with_a_fresh_hash(monkeypatch):
    """Measured on the browser suite: three files sat at 112s against a 95s cap, with a fresh hash.

    A single-file run is killed at the cap, so no honest measurement can be above it - such a record is a
    placeholder or a share of a group. Keyed to the hash alone, it is never measured again, and the file splits
    on every pass forever. Anything over the cap is not a measurement, so it is measured again.
    """
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    st = {"durations": {"tests/test_a.py": {"seconds": 112.0, "hash": "h"}}}
    assert units._needs_measure(st, "tests/test_a.py") is True
    st["durations"]["tests/test_a.py"] = {"seconds": 83.0, "hash": "h"}
    assert units._needs_measure(st, "tests/test_a.py") is False

def test_a_browser_files_cost_is_invalidated_when_the_harness_changes(tmp_path, monkeypatch):
    """A browser test's cost is the test plus the harness it drives, not the test alone.

    Measured: replacing the harness's fixed waits with conditions cut the browser suite from 1957.8s to
    1354.5s while most test files never changed. A key over the file alone called every one of them unchanged,
    six stayed recorded at the shard cap, and the heavy list kept naming them. This is the case that has to go
    red on the old key: change the harness, and a browser file's recorded cost is stale.
    """
    browser = tmp_path / "tests" / "browser"
    browser.mkdir(parents=True)
    (browser / "test_x.py").write_text("def test_a(): pass\n")
    (browser / "harness.py").write_text("# one\n")
    (browser / "conftest.py").write_text("# one\n")
    unit = tmp_path / "tests" / "test_u.py"
    unit.write_text("def test_a(): pass\n")
    monkeypatch.setattr(units, "ROOT", str(tmp_path))

    before = units._hash("tests/browser/test_x.py")
    unit_before = units._hash("tests/test_u.py")
    (browser / "harness.py").write_text("# two\n")
    assert units._hash("tests/browser/test_x.py") != before, (
        "the harness changed and the browser file's cost did not: every file would keep a duration measured "
        "against a harness that no longer exists")
    (browser / "conftest.py").write_text("# two\n")
    assert units._hash("tests/browser/test_x.py") != before, "the conftest changed and the cost did not"
    assert units._hash("tests/test_u.py") == unit_before, (
        "a unit test's cost is its own file and nothing else: the browser harness cannot invalidate it")

def test_a_placeholder_cost_is_measured_again_and_a_real_one_is_not(monkeypatch):
    """Whether a cost is a measurement is stored, not inferred from where the number sits.

    A placeholder - the cap a killed single-file measurement leaves, or a share of a group - has to be
    re-measured whatever number it holds. A real measurement of exactly the cap must not be: comparing against
    the cap instead lets a placeholder of exactly the cap through forever, and re-measures a file that really
    costs the cap on every pass, forever.
    """
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    st = {"durations": {"tests/browser/test_x.py": {"seconds": float(units.SHARD_TIMEOUT), "hash": "h",
                                                    "placeholder": True}}}
    assert units._needs_measure(st, "tests/browser/test_x.py") is True, "a placeholder must be measured again"
    st["durations"]["tests/browser/test_x.py"] = {"seconds": float(units.SHARD_TIMEOUT), "hash": "h"}
    assert units._needs_measure(st, "tests/browser/test_x.py") is False, (
        "a real measurement of exactly the cap is a measurement, and re-measuring it every pass is a loop")
    st["durations"]["tests/browser/test_x.py"] = {"seconds": 12.0, "hash": "old"}
    assert units._needs_measure(st, "tests/browser/test_x.py") is True, "a different key is a stale measurement"

def test_a_file_that_cannot_fit_one_window_is_not_measured_again(monkeypatch):
    """Measured once, did not fit, recorded as such - and left alone until the file changes.

    A record that stayed a plain placeholder above the cap was measured again on every pass, at a full window
    each time: test_screens sat in that loop at 95s a window and the pass never reached a shard. A file too big
    to measure is a file to split, not a file to measure again.
    """
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    big = units._unmeasurable_record("tests/browser/test_x.py", units.MEASURE_TIMEOUT)
    st = {"durations": {"tests/browser/test_x.py": dict(big)}}
    assert units._needs_measure(st, "tests/browser/test_x.py") is False, (
        "measured at the cap on this machine: the same window again learns nothing")
    # A record written before the limit and the machine were kept cannot say what it met, so it gets one
    # more window - and once it carries both facts it is left alone like any other. 2026-12-14: the record
    # had the limit in it from the start and nothing read it, so a file killed at a 70s window stayed
    # skipped after the cap was raised.
    legacy = {"seconds": float(units.SHARD_TIMEOUT), "hash": "h", "placeholder": True, "unmeasurable": True}
    st["durations"]["tests/browser/test_x.py"] = dict(legacy)
    assert units._needs_measure(st, "tests/browser/test_x.py") is True, "a legacy record is measured once more"
    st["durations"]["tests/browser/test_x.py"] = dict(legacy, measured_limit=units.MEASURE_TIMEOUT,
                                                      env=units._env_signature())
    assert units._needs_measure(st, "tests/browser/test_x.py") is False, "and then it is left alone"
    st["durations"]["tests/browser/test_x.py"] = {"seconds": float(units.SHARD_TIMEOUT), "hash": "h",
                                                  "placeholder": True}
    assert units._needs_measure(st, "tests/browser/test_x.py") is True, "a plain placeholder is still measured"
    st["durations"]["tests/browser/test_x.py"] = dict(big, hash="old")
    assert units._needs_measure(st, "tests/browser/test_x.py") is True, "an edited file is measured again"

