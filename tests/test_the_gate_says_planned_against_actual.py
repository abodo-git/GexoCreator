"""The gate line says what each shard was planned to cost against what it did cost.

The costs in .measure-store.json are reused across trees, and the app under test is deliberately not in their key -
so a cost can be inherited by a tree where the app got heavier. These numbers are for balancing shards, never for
claiming anything is fast, which means the only safety is visibility: a planned-against-actual line turns a stale
key into a widening gap on a green line instead of a gate that one day takes twenty minutes with nothing to explain
it. Measured 2026-12-17: the runner recorded the shard's actual seconds and nothing about what the plan believed.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _state(rows):
    return {"shards": {"tree-abc": {f"s{i}": r for i, r in enumerate(rows)}}}


def test_a_shard_that_ran_far_over_its_plan_is_named():
    u = runner()
    line = u._drift_line(_state([{"planned": 10.0, "seconds": 10.0},
                                 {"planned": 20.0, "seconds": 40.0}]), "tree-abc")
    assert "planned 30s" in line and "actual 50s" in line, line
    assert "1 ran more than 20% over" in line, line
    assert "worst 20s planned against 40s actual" in line, line


def test_a_plan_that_held_says_so_without_alarm():
    u = runner()
    line = u._drift_line(_state([{"planned": 10.0, "seconds": 10.2},
                                 {"planned": 20.0, "seconds": 21.0}]), "tree-abc")
    assert "0 ran more than 20% over" in line, line


def test_a_shard_with_no_plan_number_is_not_counted():
    """Older records carry an actual and no plan; counting them as zero planned would report every gate as
    catastrophically over its estimate."""
    u = runner()
    line = u._drift_line(_state([{"seconds": 40.0}, {"planned": 10.0, "seconds": 11.0}]), "tree-abc")
    assert "over 1 shard(s)" in line, line


def test_no_shards_yet_says_so():
    u = runner()
    assert "no shard has both" in u._drift_line({"shards": {}}, "tree-abc")
