"""A verdict another tree already paid for is not paid again by this one.

The measurements live in a store keyed by the file's bytes and the machine that measured them, so a new tree
does not re-measure everything. The unmeasurable verdict lived only in the per-tree state, so it was paid once
per tree: measured 2026-12-14, every new tree spent two windows on the same file (69s, then 90s at the cap)
before the planner was allowed to start. A verdict that is worth storing is worth storing where the other
numbers are stored.

The distinction the record has to keep: a verdict is not a measurement. Seeding an unmeasurable verdict as
"this file costs 95s" would plan a shard around a number no run ever produced.
"""
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEDGE = os.path.join("tests", "test_units_measure_wedge.py")


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _store_with_verdict(mod, tmp_path, limit):
    """A store entry exactly as the runner writes one when a measurement is killed at the cap."""
    path = tmp_path / "store.json"
    path.write_text(json.dumps({WEDGE: {"seconds": float(mod.SHARD_TIMEOUT), "hash": mod._hash(WEDGE),
                                        "env": mod._env_signature(), "unmeasurable": True,
                                        "measured_limit": round(float(limit), 1)}}))
    return path


def _empty_state():
    return {"durations": {}}


def test_a_verdict_from_the_store_is_seeded_as_a_verdict_not_as_a_measurement(tmp_path, monkeypatch):
    mod = runner()
    store = _store_with_verdict(mod, tmp_path, mod.MEASURE_TIMEOUT)
    monkeypatch.setattr(mod, "_store_path", lambda: str(store))
    state = _empty_state()
    mod._seed_from_store(state)
    rec = (state.get("durations") or {}).get(WEDGE) or {}
    assert rec.get("unmeasurable") is True, (
        "a verdict seeded as a plain measurement is a cost no run ever produced: the planner would shard "
        "this file around 95s instead of treating it as one to split")
    assert rec.get("measured_limit") == float(mod.MEASURE_TIMEOUT)


def test_a_seeded_verdict_stops_the_new_tree_measuring_it_again(tmp_path, monkeypatch):
    """The whole point: the second tree pays nothing."""
    mod = runner()
    store = _store_with_verdict(mod, tmp_path, mod.MEASURE_TIMEOUT)
    monkeypatch.setattr(mod, "_store_path", lambda: str(store))
    state = _empty_state()
    mod._seed_from_store(state)
    assert mod._needs_measure(state, WEDGE) is False


def test_a_seeded_verdict_that_met_a_smaller_window_still_gets_its_fair_try(tmp_path, monkeypatch):
    """Seeding must not smuggle a 70s verdict past the cap it was never given."""
    mod = runner()
    store = _store_with_verdict(mod, tmp_path, 70)
    monkeypatch.setattr(mod, "_store_path", lambda: str(store))
    state = _empty_state()
    mod._seed_from_store(state)
    assert mod._needs_measure(state, WEDGE) is True


def test_a_verdict_measured_on_another_machine_is_not_seeded(tmp_path, monkeypatch):
    mod = runner()
    store = _store_with_verdict(mod, tmp_path, mod.MEASURE_TIMEOUT)
    store.write_text(json.dumps({WEDGE: {"seconds": float(mod.SHARD_TIMEOUT), "hash": mod._hash(WEDGE),
                                         "env": "py0.0+other", "unmeasurable": True,
                                         "measured_limit": float(mod.MEASURE_TIMEOUT)}}))
    monkeypatch.setattr(mod, "_store_path", lambda: str(store))
    state = _empty_state()
    mod._seed_from_store(state)
    assert WEDGE not in (state.get("durations") or {})
