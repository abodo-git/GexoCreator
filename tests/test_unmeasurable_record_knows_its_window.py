"""An unmeasurable record is a verdict about a window and a machine, not only about the bytes.

The defect: a file measured once, killed at the cap, was recorded unmeasurable with the limit it met and
the tree it met it on. The record already carries `measured_limit`, and nothing ever read it - so the skip
was keyed on the file's hash alone. Raise the cap (a `--measure-limit`, a slower file trimmed) or move to a
faster machine, and the file stays skipped forever: the bytes did not change, so as far as the runner was
concerned nothing did. That is a verdict outliving what it was measured against, with the value that would
have caught it sitting in the record unread.

The other direction matters as much: a file marked unmeasurable at the cap it was given must stay skipped
when the same window comes round again, or the runner measures it every window and never reaches a shard -
which is the loop this record was introduced to stop.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEDGE = os.path.join("tests", "test_units_measure_wedge.py")


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _record(mod, limit, env=None, digest=None):
    """What the runner writes when a single-file measurement is killed at the cap."""
    return {"seconds": float(mod.SHARD_TIMEOUT), "hash": digest or mod._hash(WEDGE),
            "heavy": True, "placeholder": True, "unmeasurable": True,
            "measured_limit": round(float(limit), 1), "env": env}


def test_a_file_that_met_a_smaller_window_is_measured_again_when_more_is_on_offer():
    """It was killed at 70s because the window had 70s left. The cap is 95s. Nothing has tried the cap."""
    mod = runner()
    state = {"durations": {WEDGE: _record(mod, 70, env=mod._env_signature())}}
    assert mod.MEASURE_TIMEOUT > 70, "this test needs a cap bigger than the window it records"
    assert mod._needs_measure(state, WEDGE) is True, (
        "the file was measured in the leftovers of a window and never given the cap it was entitled to; "
        "the record says so and the runner read only the hash")


def test_a_file_that_met_the_whole_cap_stays_skipped():
    """The other direction: the same window again learns nothing, and measuring it again costs the window."""
    mod = runner()
    state = {"durations": {WEDGE: _record(mod, mod.MEASURE_TIMEOUT, env=mod._env_signature())}}
    assert mod._needs_measure(state, WEDGE) is False


def test_a_file_measured_on_another_machine_is_measured_here():
    """A verdict taken on another python, browser or machine is not a verdict about this one."""
    mod = runner()
    state = {"durations": {WEDGE: _record(mod, mod.MEASURE_TIMEOUT, env="py0.0+other-machine")}}
    assert mod._needs_measure(state, WEDGE) is True


def test_a_record_from_before_the_environment_was_written_is_measured_once_more():
    """Old records say nothing about where they were taken, so they cannot claim to be about here."""
    mod = runner()
    state = {"durations": {WEDGE: _record(mod, mod.MEASURE_TIMEOUT, env=None)}}
    assert mod._needs_measure(state, WEDGE) is True


def test_the_record_the_runner_writes_carries_the_limit_and_the_machine(monkeypatch):
    """The loop closes only if the record written now can answer the question asked next window.

    The machine probe is stubbed, not skipped: `_env_signature()` launches Chrome to read its version with a
    15s timeout per candidate, and calling it twice inside a shard measurement made this file look like a
    wedge - the window was killed at 117s with it still running. What is being proved is that the record
    CARRIES the signature, not how the signature is read."""
    mod = runner()
    monkeypatch.setattr(mod, "_env_signature", lambda: "test-machine")
    rec = mod._unmeasurable_record(WEDGE, 70, split_parts=2)
    assert rec["unmeasurable"] is True
    assert rec["measured_limit"] == 70.0
    assert rec["env"] == "test-machine", "a record with no machine in it is measured again every window"
    state = {"durations": {WEDGE: rec}}
    assert mod._needs_measure(state, WEDGE) is True, "70s against a 95s cap is still an open question"
    state["durations"][WEDGE] = mod._unmeasurable_record(WEDGE, mod.MEASURE_TIMEOUT, split_parts=2)
    assert mod._needs_measure(state, WEDGE) is False, "the cap itself was tried; measuring again learns nothing"


def test_bytes_that_changed_are_still_measured_again():
    """The guard this was built on stays: a different file is a different question."""
    mod = runner()
    state = {"durations": {WEDGE: _record(mod, mod.MEASURE_TIMEOUT, env=mod._env_signature(), digest="0" * 12)}}
    assert mod._needs_measure(state, WEDGE) is True
