"""A shard may not start in a window that cannot hold it.

Measured 2026-12-12 20:15 (log /tmp/mb16.log): window 108, budget 100. Shard 2 went green at 70.4s, then
shard 3 started at elapsed 90s with 18s of window left, against an 88s allowance. The window died at its own
timeout, shard 3's work was thrown away, and the next window said so in the only words it had: "the last
browser window ... killed by signal 15, which is the window's timeout - NOT RUN (not a red, not an absence)".
A step may not outlive its window - the same rule the measurement limit, the killed run's pipe and the shard
timeout already follow, one layer up.

Pinned here: the decision that starts a shard asks the window, not just the clock. A shard whose expected
cost does not fit what is left is deferred and given a fresh window; an unmeasured file is still attempted,
because that attempt is what splits it; and a deferral is never a pass - it leaves the shard unrecorded, so
the run ends "NOT a full pass" with a non-zero code.
"""
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def state_with(durations):
    return {"durations": durations, "shards": {}, "head": "tree-x", "split": {}}


def measured(seconds):
    return {"seconds": float(seconds), "hash": "abc"}


def unmeasured(limit):
    return {"seconds": 95.0, "hash": "abc", "heavy": True, "placeholder": True, "unmeasurable": True,
            "measured_limit": limit}


def test_the_shard_that_killed_the_window_is_deferred():
    """18s of window left, a shard that needs 83s: starting it is the defect, whatever its allowance says."""
    u = runner()
    state = state_with({"tests/browser/test_x.py": measured(83)})
    start, allowance, why = u.window_gives_shard(left=18.0, need=u.shard_need(state, ["tests/browser/test_x.py"]),
                                                 shard_timeout=88)
    assert start is False, f"a shard needing 83s was started with 18s left of window (allowance {allowance})"
    assert "18" in why or "window" in why, why


def test_a_shard_that_fits_the_window_left_still_starts():
    """The rule must not starve the gate: 83s of shard in the 86s a fresh window offers is a start."""
    u = runner()
    state = state_with({"tests/browser/test_x.py": measured(83)})
    start, allowance, why = u.window_gives_shard(left=86.0, need=u.shard_need(state, ["tests/browser/test_x.py"]),
                                                 shard_timeout=88)
    assert start is True, why
    assert allowance >= 83, f"the shard needs 83s and the window gave it {allowance}s"


def test_the_allowance_is_what_is_left_not_the_cap():
    """The cap is 95s; a window with 60s left may not hand out 95."""
    u = runner()
    start, allowance, why = u.window_gives_shard(left=60.0, need=None, shard_timeout=95)
    assert allowance < 95, why
    assert allowance <= 60, f"a window with 60s left gave a shard {allowance}s"


def test_a_window_with_too_little_left_holds_no_shard_at_all():
    """Below the floor a shard cannot honestly run one file, measured or not."""
    u = runner()
    start, allowance, why = u.window_gives_shard(left=12.0, need=None, shard_timeout=88)
    assert start is False, why


def test_an_unmeasured_file_is_still_attempted():
    """A file that never returned inside the cap has no expected cost: the attempt is what splits it."""
    u = runner()
    state = state_with({"tests/browser/test_screens.py": unmeasured(95)})
    assert u.shard_need(state, ["tests/browser/test_screens.py"]) is None
    start, allowance, why = u.window_gives_shard(left=86.0, need=None, shard_timeout=88)
    assert start is True, why


def test_a_part_of_a_file_costs_what_its_file_cost_was_measured_at():
    """Parts inherit nothing: a part with no measurement of its own is unmeasured, not free."""
    u = runner()
    state = state_with({"tests/browser/test_x.py": measured(83)})
    assert u.shard_need(state, ["tests/browser/test_x.py::test_a"]) is None


@pytest.mark.parametrize("need,left,expected", [
    (83, 18, False),      # the shard that took the window down on 2026-12-12
    (83, 86, True),       # the same shard in a fresh window
    (20, 21, False),      # 21s left: 20s of shard plus the cleanup does not fit
    (20, 60, True),
])
def test_the_decision_is_a_rule_and_not_a_feeling(need, left, expected):
    u = runner()
    start, allowance, why = u.window_gives_shard(left=float(left), need=float(need), shard_timeout=88)
    assert start is expected, f"need {need}s with {left}s left: {why}"
