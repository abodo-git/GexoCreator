"""A write that arrives under a name the census cannot classify must be seen, and explained.

`write_census.py` counts the writes it knows (`PRIMITIVES`) and prints every other call whose name looks like a
write as an unclassified candidate. Those candidates are checked by hand today; this file is that check, written
down. Each one records what the call actually does, so a reader can disagree with it, and the test fails when a
new candidate appears - naming it and asking for a reason that says what it does, not that it is "not a write".

It fails only for a call whose name looks like a write. Ordinary refactoring - a new helper, a renamed local, a
line moved - changes no candidate, so the gate stays quiet and people keep reading it.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import write_census  # noqa: E402

SNAPSHOT = os.path.join(ROOT, "tests", "census_unclassified.json")


def _recorded():
    with open(SNAPSHOT, encoding="utf-8") as f:
        return {(r["file"], r["function"], r["call"]): r["reason"] for r in json.load(f)}


def _now():
    files, unclassified = write_census.census()
    out = {}
    for rel, items in unclassified.items():
        for r in items:
            out[(rel, r["function"], r["call"])] = True
    return out


def test_no_new_write_shaped_call_arrives_unexplained():
    recorded, now = _recorded(), _now()
    new = sorted(k for k in now if k not in recorded)
    assert not new, (
        "these calls look like writes and the census cannot classify them, so nobody has said what they do:\n"
        + "\n".join(f"  {f} {fn}() calls {c}" for f, fn, c in new)
        + "\nAdd each to tests/census_unclassified.json with a reason that says what the call actually does, "
          "or to write_census.PRIMITIVES if it is a write.")


def test_no_reason_is_left_for_a_call_that_is_gone():
    """A snapshot that keeps entries nobody can find is a list of beliefs, not a record."""
    recorded, now = _recorded(), _now()
    stale = sorted(k for k in recorded if k not in now)
    assert not stale, ("these entries describe calls that are no longer there, so the reason is stale:\n"
                       + "\n".join(f"  {f} {fn}() calls {c}" for f, fn, c in stale))


def test_every_reason_says_what_the_call_does():
    """The reason has to be checkable: a shape, not the words "not a write"."""
    weak = [(k, why) for k, why in _recorded().items() if len(why) < 20 or why.strip().lower() in
            {"not a write", "not a file write", "harmless"}]
    assert not weak, "these reasons do not say what the call does:\n" + "\n".join(f"  {k}: {why!r}" for k, why in weak)
