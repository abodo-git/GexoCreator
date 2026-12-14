"""The plan line must name the target the partition was actually cut for.

Measured 2026-12-14: two plans printed "target 100s a shard" on consecutive trees while the
numbers they were cut for were about 85s (preflight already cached) and about 59s (the window that
paid preflight). The constant was printed, not the number in force, so the log could not be
reconciled with its own shard counts - 21 shards from 1427.8s, then 28 from 1435.6s, same total.
"""
from tools import units


def test_the_plan_line_names_the_target_it_was_sized_for(monkeypatch):
    monkeypatch.setattr(units, "_cost", lambda st, f: 60.0)
    monkeypatch.setattr(units, "_hash", lambda p: "h")
    state = {}
    groups, _load = units._shards(state, 59)
    state["groups_target"] = 59
    line = units._plan_line(state, groups)
    assert "target 59s" in line, f"the plan line does not say the target it was cut for: {line}"


def test_the_plan_line_still_says_something_for_a_plan_with_no_target_on_record(monkeypatch):
    monkeypatch.setattr(units, "_cost", lambda st, f: 60.0)
    monkeypatch.setattr(units, "_hash", lambda p: "h")
    state = {}
    groups, _load = units._shards(state, 59)
    line = units._plan_line(state, groups)
    assert "target" in line, line
