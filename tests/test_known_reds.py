"""A known-reds list is only worth having if it can refuse: these are the ways it must."""

from tools.units import known_reds_verdict

RED = "tests/browser/test_snackbar_scroll.py::test_a_confirmation_does_not_move_the_page_it_confirms"
OTHER = "tests/test_something.py::test_something"
ENTRIES = [{"test": RED, "cause": "a cause", "registered": "2026-12-10", "assertions": 1}]


def test_a_listed_red_does_not_block():
    verdict, named = known_reds_verdict([RED], ENTRIES, baseline=1)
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
    verdict, _ = known_reds_verdict([RED], [{"test": RED, "registered": "2026-12-10", "assertions": 1}], 1)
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
