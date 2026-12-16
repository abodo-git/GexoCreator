"""A shard must fit the budget the loop runs it with, not only the window around it.

Measured 2026-12-16: with --window 95 --budget 50 the plan cut shards for 85s (shard_timeout - 10) and the
window could spend 50s, so shard after shard was "did not fit" and deferred - 142 such lines in one loop,
and the loop needed 31 windows for 35 shards instead of 28. The size a shard is cut for has to be the
smaller of the two: the window's own limit, and the budget the loop will actually spend before it stops.
"""
from tools import units


def test_the_target_is_cut_for_the_budget_when_the_budget_is_the_smaller_of_the_two():
    assert units._target_seconds(shard_timeout=85, budget=70) == 60
    assert units._target_seconds(shard_timeout=85, budget=50) == 40


def test_the_target_still_follows_the_window_when_the_budget_is_the_bigger_one():
    assert units._target_seconds(shard_timeout=85, budget=200) == 75


def test_the_target_never_goes_below_the_floor_a_shard_needs():
    assert units._target_seconds(shard_timeout=85, budget=10) == 20
