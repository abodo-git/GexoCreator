"""A red inside a split part has to reach the known-red verdict.

Measured 2026-12-10 on the browser gate: all 21 shards ran, 128 of 129 tests passed, and the one red was the
registered snackbar test inside shard 4 part 1. The tally counted it in the total and then reported "a red
with no test id", because it read each top-level group's record and a split group has none - only its parts
do. The verdict could not tell a registered red from a new one, which is the whole point of the list.
"""
import importlib.util
import json
import os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RED = "tests/browser/test_snackbar_scroll.py::test_a_confirmation_does_not_move_the_page_it_confirms"


def state_with_a_split_part_failing():
    u = runner()
    group = ["tests/browser/test_snackbar_scroll.py"]
    part = [RED, "tests/browser/test_snackbar_scroll.py::test_a_confirmation_does_not_yank_a_list_the_user_is_reading"]
    store = "tree-0123456789ab"
    state = {"shards": {store: {u._key(part): {"passed": 1, "failed": 1, "skipped": 0, "seconds": 36.5,
                                              "returncode": 1, "files": part,
                                              "failure": {"test": RED, "message": "AssertionError: 50px"}}}},
             "split": {u._key(group): {"ids": {group[0]: part}, "kids": [part]}}}
    return u, group, store, state


def test_a_red_in_a_split_part_reaches_the_verdict():
    u, group, store, state = state_with_a_split_part_failing()
    failing = u._failing_tests(state, store, [group])
    assert failing == [RED], f"the split part's red did not reach the verdict: {failing!r}"


def test_the_verdict_calls_that_red_registered_not_unattributable():
    u, group, store, state = state_with_a_split_part_failing()
    failing = u._failing_tests(state, store, [group])
    entries = [{"test": RED, "cause": "the overlay's removal re-derives the list's extent",
                "registered": "2026-12-10", "expires": "2026-12-24", "assertions": 1}]
    verdict, named = u.known_reds_verdict(failing, entries, 1, today=date(2026, 12, 11))
    assert verdict == "listed", f"a registered red in a split part was judged {verdict!r}: {named!r}"
