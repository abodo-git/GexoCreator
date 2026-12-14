"""A file that had to be split has to say whether the split earned its boots.

The case this covers, measured: test_snackbar_scroll.py ran 78.7s whole, was split because a window could
not hold it, and its two parts came to 54.1 + 33.1 = 87.2s - the split cost 8.5s rather than saving any,
because every part pays another Chrome boot. Nothing in the runner noticed. The parts were green, so the
shard was green, and the only trace of the 8.5s was in two log lines nobody adds up.

So a split now carries a verdict in three states, not two: it fits the window and should be run whole; it
does not fit and the split earns its keep; it does not fit and the split costs more than it saves, which is
not a split decision at all but a file that needs fewer boots. That third state is the finding, and these
tests hold the runner to naming it with the numbers that prove it.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("units_runner", os.path.join(ROOT, "tools", "units.py"))
units = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(units)

FILE = "tests/browser/test_example.py"
A = [FILE + "::test_one", FILE + "::test_two"]
B = [FILE + "::test_three"]


def test_a_file_that_fits_the_window_gets_no_split_at_all():
    """The first state. 70s inside an 85s window is a file to run whole; splitting it pays a boot per part
    to save nothing, and a runner that keeps that split is paying for a decision nobody made."""
    v = units._split_verdict(70.0, 95.0, 85.0, boot=3.4)
    assert v["fits"] is True
    assert v["verdict"] == "fits-whole"
    assert v["needs_structure"] is False
    assert "run it whole" in units._split_line(dict(v, file=FILE))


def test_a_file_that_does_not_fit_and_splits_cheaper_keeps_its_split():
    v = units._split_verdict(200.0, 150.0, 85.0, boot=3.4)
    assert v["fits"] is False
    assert v["verdict"] == "split-earns-it"
    assert v["needs_structure"] is False
    assert v["delta"] == -50.0


def test_a_split_that_costs_more_than_the_whole_is_flagged_with_the_number():
    """The third state, on numbers like the ones this suite actually produced: test_screens at 95s against
    an 85s window, split into parts that cost more than the whole. The line has to carry both totals and
    say what the difference means, because 'it split' and 'the split cost 23.3s' are different findings."""
    v = units._split_verdict(95.0, 118.3, 85.0, boot=3.4)
    assert v["fits"] is False
    assert v["needs_structure"] is True
    assert v["verdict"] == "needs-structure"
    assert v["delta"] == 23.3
    line = units._split_line(dict(v, file=FILE))
    assert "95.0" in line and "118.3" in line
    assert "fewer boots" in line
    assert "does not fit the 85s window" in line


def test_the_snackbar_numbers_are_the_fits_whole_case_not_a_structural_one():
    """78.7s whole inside an 85s window: the split that actually happened there was never necessary, and the
    runner's job is to say so rather than to keep paying two boots for it."""
    v = units._split_verdict(78.7, 87.2, 85.0, boot=3.4)
    assert v["fits"] is True
    assert v["needs_structure"] is False
    assert v["verdict"] == "fits-whole"


def test_a_split_with_no_trusted_whole_gets_no_verdict():
    """A placeholder or a share of a group is a number about something else. Comparing parts against one of
    those would invent a finding, so the runner says it has none instead."""
    v = units._split_verdict(None, 87.2, 85.0)
    assert v["verdict"] == "unknown-whole"
    assert v["needs_structure"] is False
    assert "whole not measured" in units._split_line(dict(v, file=FILE))


def test_the_parts_total_adds_up_nested_splits():
    c = [FILE + "::test_three", FILE + "::test_four"]
    # the runner holds SplitRecords, so the test holds SplitRecords: a stand-in of a different shape can never
    # catch a defect in that shape's interface (2026-12-10: three truthiness defects survived tests that did)
    st = {"split": {units._key([FILE]): units.SplitRecord([A, c], {FILE: A + c}),
                    units._key(c): units.SplitRecord([c[0:1], c[1:]], {FILE: c})},
          "part_seconds": {units._key(A): 54.1, units._key(c[0:1]): 20.0, units._key(c[1:]): 13.1}}
    # the state holds the record; the runner hands _parts_total the parts, so the test does the same
    total, missing = units._parts_total(st, units._split_kids(st["split"][units._key([FILE])]))
    assert missing == 0
    assert total == 87.2, total


def test_a_total_with_a_hole_in_it_is_not_a_total():
    st = {"split": {units._key([FILE]): units.SplitRecord([A, B], {FILE: A + B})},
          "part_seconds": {units._key(A): 54.1}}
    # the state holds the record; the runner hands _parts_total the parts, so the test does the same
    total, missing = units._parts_total(st, units._split_kids(st["split"][units._key([FILE])]))
    assert missing == 1
    assert total == 54.1


def test_only_a_real_measurement_of_this_version_counts_as_the_whole(monkeypatch):
    monkeypatch.setattr(units, "_hash", lambda path: "h1")
    group = [FILE]
    for rec in ({"hash": "h0", "seconds": 78.7},                      # measured a different version
                {"hash": "h1", "seconds": 85.0, "placeholder": True},  # a share of a group
                {"hash": "h1", "seconds": 85.0, "unmeasurable": True},  # a killed single-file measurement
                {}):
        st = {"durations": {FILE: rec}}
        assert units._whole_measurement(st, group) is None, rec
    st = {"durations": {FILE: {"hash": "h1", "seconds": 78.7}}}
    assert units._whole_measurement(st, group) == 78.7


def test_the_verdicts_that_need_a_structural_fix_come_first():
    st = {"split_verdict": {
        units._key([FILE]): dict(units._split_verdict(200.0, 150.0, 85.0, boot=3.4), file="tests/browser/a.py"),
        units._key(["tests/browser/b.py"]): dict(units._split_verdict(95.0, 118.3, 85.0, boot=3.4),
                                                 file="tests/browser/b.py")}}
    lines = units._split_lines(st).splitlines()
    assert "b.py" in lines[0]
    assert "fewer boots" in lines[0]
    assert "earns its boots" in lines[1]


def test_no_splits_says_so_rather_than_printing_nothing():
    assert "none" in units._split_lines({})


def test_the_heavy_list_says_what_kind_of_number_each_entry_is(tmp_path, monkeypatch):
    """The list printed test_screens at 95s when the file cost 101.5s, with nothing to say the 95 was the
    cap. A number whose provenance is not printed gets believed for the wrong reason, so every entry now
    carries what it is: measured, a share of a group, the cap, or an unmeasurable record."""
    (tmp_path / "tests").mkdir()
    for name in ("test_capped.py", "test_shared.py", "test_killed.py", "test_real.py"):
        (tmp_path / "tests" / name).write_text("")
    monkeypatch.setattr(units, "ROOT", str(tmp_path))
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    st = {"durations": {
        "tests/test_capped.py": {"seconds": float(units.SHARD_TIMEOUT), "hash": "h", "placeholder": True},
        "tests/test_shared.py": {"seconds": 70.0, "hash": "h", "placeholder": True},
        "tests/test_killed.py": {"seconds": float(units.SHARD_TIMEOUT), "hash": "h",
                                 "placeholder": True, "unmeasurable": True},
        "tests/test_real.py": {"seconds": 101.5, "hash": "h"}}}
    line = units._heavy_line(st)
    assert "test_real.py 102s (measured)" in line, line
    assert "test_capped.py 95s (the cap, not a measurement)" in line, line
    assert "test_shared.py 70s (a share of a group, not a measurement)" in line, line
    assert "test_killed.py 95s (unmeasurable, killed at the cap)" in line, line
    assert line.index("test_real.py") < line.index("test_capped.py"), "biggest number first"


def test_a_failed_whole_run_is_never_recommended():
    """GUARD, NOT THE PROOF.

    This test cannot pass on the build before 0e2cf67 for a structural reason - _split_verdict had no
    whole_failed argument - so passing it here does not show that a test caught the defect. The proof that
    the behaviour was wrong is the line the gate printed that night:

        split: test_ar_card.py whole 85.0s fits the 85s window, parts 87.2s (+2.2s) - run it whole

    printed for a file whose whole run had already timed out at that hash. This test is what stops it
    coming back; it is not the evidence that it was there.

    Tonight's exact string, from the closing report of the gate that had already recorded the failure:
    "split: test_ar_card.py whole 85.0s fits the 85s window, parts 87.2s (+2.2s) - run it whole".

    The record knew better - whole_failed held the hash - and the line did not read it. A runner must never
    recommend a run it has already recorded as failed, so the verdict reads the outcome, not the arithmetic.
    """
    v = units._split_verdict(85.0, 87.2, 85.0, whole_failed=True, boot=3.4)
    assert v["verdict"] == "whole-failed"
    line = units._split_line(dict(v, file=FILE))
    assert "run it whole" not in line, line
    assert "timed out" in line and "split stands" in line, line


def test_the_decision_lines_cannot_be_read_as_a_timeout():
    """Its own author misread "the recorded split no longer names every test in X - dropped it and running
    the file again" as a timeout. A line that reports a decision must say so, and a line that reports a
    timeout must not read like one, so the two cannot be confused by anyone reading the log later."""
    dropped = units._dropped_split_line("shard 6/18", "tests/browser/test_x.py", "fits the 85s window", 85.0)
    stale = units._stale_split_line("shard 6/18", "tests/browser/test_x.py")
    timeout = units._timeout_split_line("shard 6/18", 85.0, 2)
    for line in (dropped, stale):
        assert "decision" in line, line
        assert "did not fit" not in line, line
    assert "did not fit" in timeout and "decision" not in timeout, timeout


def test_a_measurement_equal_to_the_effective_timeout_is_not_a_fit():
    """test_ar_card.py measured 85.0s against an 85s effective timeout, was judged fitting, ran whole, and
    timed out - a window spent learning what the comparison could have said. A fit needs room for the boot
    the file will pay, so a measurement equal to the timeout is not a fit."""
    assert units._fits_window(85.0, 85.0, 3.4) is False
    # the boundary moved on 2026-12-11 by decision, not by drift: a run has to land inside nine tenths of
    # the window (FIT_MARGIN), because 94.3s and 95.0s against a 95s window split the same file on one run
    # and ran it whole on the next. The subject of this test is unchanged - a measurement with no room for
    # the boot is not a fit - so the inside case is now a number that really is inside.
    assert units._fits_window(75.0, 85.0, 3.4) is True     # 92% of the window: inside the 97% margin
    assert units._fits_window(82.0, 85.0, 3.4) is False


def test_a_fit_with_no_measured_boot_says_so_instead_of_inventing_one():
    """The margin is a measured boot, not a constant somebody liked. With no boot on record the line says so
    and the file is not treated as fitting, because guessing the margin is how the boundary case got missed."""
    assert units._fits_window(70.0, 85.0, None) is False
    line = units._fit_line("tests/browser/test_x.py", 70.0, 85.0, None)
    assert "no measured boot" in line, line
    line = units._fit_line("tests/browser/test_x.py", 70.0, 85.0, 3.4)
    assert "3.4s" in line and "85s" in line, line


def test_the_boundary_case_through_the_same_path_the_runner_uses():
    """The behavioural red for the margin: this is the old build's own decision path, and on it a file whose
    measurement equals the timeout comes out fitting. Fed the same numbers the gate fed it - ar_card at
    85.0s against an 85s timeout - the old build answered "fits-whole" and the file then timed out."""
    # called exactly as the old build could be called, so this fails there for a behavioural reason
    v = units._split_verdict(85.0, 87.2, 85.0)
    assert v["verdict"] != "fits-whole", v
    assert v["fits"] is False, v


def test_a_record_says_what_it_depended_on(monkeypatch):
    """The dependency used to exist only as a combined digest, so a record could not answer what it depended
    on and a docstring had to ask a person to remember. The parts are data now."""
    # A real file, because the digests are of real bytes: this named test_screens.py, which was split into
    # test_screens_controls.py and test_screens_publish.py on 2026-12-14, and a missing file hashes to
    # nothing - the paths still matched and every digest came back short. The assert above the list says
    # the file has to exist, so the next rename fails here and says why.
    path = "tests/browser/test_screens_publish.py"
    assert os.path.exists(os.path.join(units.ROOT, path)), f"{path} is not there: this test needs a real file"
    parts = units._key_parts(path)
    assert [p for p, _ in parts] == [path,
                                     os.path.join("tests", "browser", "harness.py"),
                                     os.path.join("tests", "browser", "conftest.py")]
    assert all(len(d) == 12 for _, d in parts)


def test_a_shared_part_change_is_named_and_counted(monkeypatch):
    """A harness change invalidated all 33 browser costs and the pass printed nothing about why. Now the
    change names the shared file and how many costs it invalidated."""
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    monkeypatch.setattr(units, "_key_parts",
                        lambda path: [(path, "own"), (os.path.join("tests", "browser", "harness.py"), "new")])
    st = {"durations": {"tests/browser/test_a.py": {
        "seconds": 10.0, "hash": "h",
        "key_parts": [["tests/browser/test_a.py", "own"],
                      [os.path.join("tests", "browser", "harness.py"), "old"]]}}}
    changed = units._changed_parts(st, "tests/browser/test_a.py")
    assert changed == [(os.path.join("tests", "browser", "harness.py"), True)], changed


def test_a_record_written_before_the_parts_existed_makes_no_claim(monkeypatch):
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    st = {"durations": {"tests/browser/test_a.py": {"seconds": 10.0, "hash": "h"}}}
    assert units._changed_parts(st, "tests/browser/test_a.py") == []


def test_the_shadow_estimate_arithmetic_and_its_limits(monkeypatch):
    """The estimate is measured - boots x boot then + boots x boot now. It is stored and printed, and it is
    not allowed to decide anything: an estimate that under-predicts sizes a shard too small, the shard times
    out, and whole_failed gets recorded for a file that never failed."""
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    monkeypatch.setattr(units, "_boot_seconds", lambda state: 2.5)
    st = {"durations": {"tests/browser/test_a.py": {"seconds": 90.0, "hash": "h", "boots": 15, "boot": 3.5}}}
    assert units._shadow_estimate(st, "tests/browser/test_a.py") == 75.0
    # no boots recorded, or no boot cost today: no estimate rather than a guess
    assert units._shadow_estimate({"durations": {"tests/browser/test_a.py": {"seconds": 90.0, "hash": "h"}}},
                                  "tests/browser/test_a.py") is None
    monkeypatch.setattr(units, "_boot_seconds", lambda state: None)
    assert units._shadow_estimate(st, "tests/browser/test_a.py") is None


def test_an_estimate_never_sizes_a_shard(monkeypatch):
    """_cost is what the planner packs shards from, and it must not read the estimate at all."""
    monkeypatch.setattr(units, "_hash", lambda path: "h")
    monkeypatch.setattr(units, "_boot_seconds", lambda state: 0.5)
    st = {"durations": {"tests/browser/test_a.py": {"seconds": 90.0, "hash": "h", "boots": 15, "boot": 3.5,
                                                    "estimate": 12.0}}}
    assert units._cost(st, "tests/browser/test_a.py") == 90.0


def test_a_red_shard_records_what_actually_failed():
    """A shard used to print "4 passed, 1 failed" and throw the assertion away, so learning which assertion
    it was meant running the file until it failed again. For an intermittent failure that is the wrong way
    to learn it."""
    out = """tests/browser/test_x.py::test_a_thing F
=========================== short test summary info ============================
FAILED tests/browser/test_x.py::test_a_thing - AssertionError: the page moved
E       AssertionError: the page moved when a confirmation appeared: it was scrolled to 664 and the bar
E       assert 614 == 664
1 failed in 16.16s
"""
    got = units._failure_detail(out)
    assert got["test"] == "tests/browser/test_x.py::test_a_thing"
    assert "614 == 664" in got["message"], got
    assert units._failure_detail("5 passed in 71.7s") is None
