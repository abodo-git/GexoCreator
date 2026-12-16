"""A known-reds list is only worth having if it can refuse: these are the ways it must."""

from datetime import date

from tools.units import known_reds_verdict

RED = "tests/browser/test_snackbar_scroll.py::test_a_confirmation_does_not_move_the_page_it_confirms"
OTHER = "tests/test_something.py::test_something"
# a registration that is allowed to pass today: a cause, a date it was registered, and a date it
# stops being allowed - an entry with no expiry is now refused, which is what the tests below pin
ENTRIES = [{"test": RED, "cause": "a cause", "registered": "2026-12-10", "expires": "2026-12-24",
            "assertions": 1}]


def test_a_listed_red_does_not_block():
    verdict, named = known_reds_verdict([RED], ENTRIES, baseline=1, today=date(2026, 12, 11))
    assert verdict == "listed" and named == [RED]


def test_a_red_off_the_list_blocks():
    verdict, named = known_reds_verdict([OTHER], ENTRIES, baseline=1)
    assert verdict == "off-list" and named == [OTHER]


def test_a_listed_red_and_an_unlisted_one_still_blocks():
    verdict, named = known_reds_verdict([RED, OTHER], ENTRIES, baseline=1)
    assert verdict == "off-list" and named == [OTHER]


def test_a_list_that_grew_blocks_even_when_every_red_is_listed():
    verdict, _ = known_reds_verdict([RED], ENTRIES, baseline=0)
    assert verdict == "grew"


def test_a_red_with_no_test_id_is_not_a_listed_red():
    verdict, _ = known_reds_verdict([""], ENTRIES, baseline=1)
    assert verdict == "off-list"


def test_an_entry_with_no_cause_is_not_a_listed_red():
    """A registration with a date but no reason is still not a registration."""
    verdict, _ = known_reds_verdict(
        [RED], [{"test": RED, "registered": "2026-12-10", "expires": "2026-12-24", "assertions": 1}], 1,
        today=date(2026, 12, 11))
    assert verdict == "off-list"


def test_no_reds_at_all_is_not_this_function_is_problem():
    verdict, named = known_reds_verdict([], ENTRIES, baseline=1)
    assert verdict == "off-list" and named


def _shard(returncode, test=None, expected=8, passed=7, failed=1):
    rec = {"returncode": returncode, "expected": expected, "passed": passed, "failed": failed, "skipped": 0}
    if test:
        rec["failure"] = {"test": test, "message": "the page moved"}
    return rec


def test_a_shard_whose_only_failure_is_a_listed_red_counts_as_done(monkeypatch):
    """The gate must be able to close on a tree carrying a known red.

    `ran` counts green shards, and the known-reds verdict only runs when every shard is in, so a shard that
    failed on a registered red had to count as done or the verdict could never be reached - the wiring was
    dead for its own case. Measured on the browser gate at c01d5e7: shard 4 recorded the snackbar red and the
    run printed "3 of 18 shards green ... NOT a full pass" on every window.
    """
    from tools import units as u

    monkeypatch.setattr(u, "_known_reds", lambda: ENTRIES)
    state = {"shards": {"tree-x": {u._key(["tests/browser/test_snackbar_scroll.py"]):
                                   _shard(1, RED)}}}
    assert u._group_green(state, "tree-x", ["tests/browser/test_snackbar_scroll.py"]) is True


def test_a_shard_that_failed_off_the_list_is_not_done(monkeypatch):
    from tools import units as u

    monkeypatch.setattr(u, "_known_reds", lambda: ENTRIES)
    state = {"shards": {"tree-x": {u._key(["tests/browser/test_snackbar_scroll.py"]):
                                   _shard(1, "tests/browser/test_other.py::test_x")}}}
    assert u._group_green(state, "tree-x", ["tests/browser/test_snackbar_scroll.py"]) is False


def _plan_state(returncode=0, test=None, expected=8, ran=8):
    from tools import units as u

    rec = {"returncode": returncode, "expected": expected, "passed": ran, "failed": 0, "skipped": 0}
    if test:
        rec["passed"], rec["failed"] = ran - 1, 1
        rec["failure"] = {"test": test, "message": "the page moved"}
    group = ["tests/browser/test_snackbar_scroll.py"]
    return {"shards": {"tree-x": {u._key(group): rec}}}, group


def test_the_loop_skips_a_shard_that_ran_green():
    from tools import units as u

    state, group = _plan_state()
    assert u.shard_plan(state, "tree-x", group, 85) == "done"


def test_the_loop_skips_a_shard_whose_only_failure_is_a_listed_red(monkeypatch):
    """The decision the loop makes, not just the summary's: this is the one that was duplicated and drifted."""
    from tools import units as u

    monkeypatch.setattr(u, "_known_reds", lambda: ENTRIES)
    state, group = _plan_state(returncode=1, test=RED)
    assert u.shard_plan(state, "tree-x", group, 85) == "done"


def test_the_loop_does_not_skip_a_shard_with_an_off_list_failure(monkeypatch):
    from tools import units as u

    monkeypatch.setattr(u, "_known_reds", lambda: ENTRIES)
    state, group = _plan_state(returncode=1, test="tests/browser/test_other.py::test_x")
    assert u.shard_plan(state, "tree-x", group, 85) == "whole"


def test_a_shard_never_run_is_run_whole():
    from tools import units as u

    assert u.shard_plan({"shards": {"tree-x": {}}}, "tree-x", ["tests/browser/test_a.py"], 85) == "whole"


def test_no_budget_left_is_out_of_time_not_a_run():
    from tools import units as u

    assert u.shard_plan({"shards": {"tree-x": {}}}, "tree-x", ["tests/browser/test_a.py"], 85,
                        out_of_time=True) == "out-of-time"


def test_a_split_that_no_longer_covers_its_group_is_recut():
    from tools import units as u

    group = ["tests/browser/test_a.py"]
    state = {"shards": {"tree-x": {}}, "split": {u._key(group): [["tests/browser/test_a.py::test_1"]]}}
    assert u.shard_plan(state, "tree-x", group, 85) == "stale-split"


def test_a_registration_with_no_expiry_stops_the_gate():
    """A red allowed forever is a red that was quietly reclassified as acceptable.

    docs/VERIFICATION.md: "the registration carries why it is allowed and the date on which it stops being
    allowed. A registered red that never expires is a red that was quietly reclassified as acceptable."
    Measured 2026-12-11: the snackbar entry carried `registered` and no expiry, and this function read no
    expiry even when one was there, so the gate would have accepted it for as long as the repo exists.
    """
    no_expiry = [{"test": RED, "cause": "a cause", "registered": "2026-12-10", "assertions": 1}]
    verdict, named = known_reds_verdict([RED], no_expiry, baseline=1, today=date(2026, 12, 11))
    assert verdict == "expired", f"an entry with no expiry date was accepted: {verdict} {named}"


def test_a_registration_past_its_expiry_stops_the_gate():
    stale = [{"test": RED, "cause": "a cause", "registered": "2026-12-10", "expires": "2026-12-10",
              "assertions": 1}]
    verdict, named = known_reds_verdict([RED], stale, baseline=1, today=date(2026, 12, 11))
    assert verdict == "expired" and named == [RED]


def test_a_registration_inside_its_expiry_still_lets_the_gate_close():
    live = [{"test": RED, "cause": "a cause", "registered": "2026-12-10", "expires": "2026-12-24",
             "assertions": 1}]
    verdict, named = known_reds_verdict([RED], live, baseline=1, today=date(2026, 12, 11))
    assert verdict == "listed" and named == [RED]


def test_the_reds_line_separates_a_registered_red_from_a_new_one(monkeypatch):
    """Shard 4 part 1 prints "1 passed, 1 failed" and that is all it says.

    A new red in the same shard on a later run prints the identical sentence, so the only reader who could
    tell them apart is one who remembers. The line has to name both halves.
    """
    from tools import units as u
    monkeypatch.setattr(u, "_known_reds", lambda: ENTRIES)
    registered = u._reds_line("shard 4/19", _shard(1, test=RED))
    assert "1 failed" in registered and "1 registered" in registered and "0 new" in registered, registered
    fresh = u._reds_line("shard 4/19", _shard(1, test=OTHER))
    assert "0 registered" in fresh and "1 new" in fresh, fresh
    anonymous = u._reds_line("shard 4/19", _shard(1))
    assert "0 registered" in anonymous and "1 new" in anonymous, anonymous


# ---- an entry that stops failing is a licence to break it again

def test_a_registration_that_no_longer_fails_is_reported():
    """The half of the list nobody was checking: a red that gets fixed and stays on it."""
    from tools.units import stale_registrations
    assert stale_registrations(ENTRIES, []) == [RED]


def test_a_registration_that_still_fails_is_not_reported():
    from tools.units import stale_registrations
    assert stale_registrations(ENTRIES, [RED]) == []


def test_a_registration_is_only_stale_for_the_suite_it_belongs_to():
    """The one file covers both suites, so the browser gate must not call a unit registration stale."""
    from tools.units import _suite_entries
    assert _suite_entries(ENTRIES, browser=True) == ENTRIES
    assert _suite_entries(ENTRIES, browser=False) == []
    unit = [{"test": OTHER, "cause": "a cause", "registered": "2026-12-10", "expires": "2026-12-24"}]
    assert _suite_entries(unit, browser=False) == unit
    assert _suite_entries(unit, browser=True) == []


def test_the_gate_asks_the_question_in_both_of_its_verdicts():
    """A green pass and a pass carrying a registered red both have to notice a stale entry: a check that only
    lives in one branch is a check that silently stops running the day the other branch is the one taken."""
    import os
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "tools", "units.py"), encoding="utf-8").read()
    assert src.count("stale_registrations(") >= 3, (
        "the definition and both verdict branches must call it; found "
        f"{src.count('stale_registrations(')} mention(s)")
    assert "no longer fails" in src


def test_the_gate_states_the_age_of_a_registration_and_the_days_it_has_left():
    """A registered date is not an age: the line read the same on the day it was registered and forty days
    later, so nothing in the log said whether a registration was being watched or had been sitting there."""
    from datetime import date as _d
    from tools import units

    entries = [{"test": RED, "registered": "2026-12-10", "expires": "2026-12-24"}]
    line = units.registration_age_line(entries, today=_d(2026, 12, 16))
    assert "6 day(s) old" in line and "2026-12-10" in line, line
    assert "8 day(s)" in line and "2026-12-24" in line, line
