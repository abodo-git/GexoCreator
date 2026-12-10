"""A split is judged against the ids it was cut from, and stale means those ids moved.

Two questions were answered by one check. Whether a split ran everything it was cut from is local and closed by
the record; whether a file got run at all is global and belongs to the union across groups. Re-deriving the
population from the file at read time asked the local check the global question, so on 2026-12-10 a browser
group owning half of test_switch_offer.py's six ids reported "covers: False" every window, re-ran the whole file,
timed out at 80s of a 95s window, and did it again - twice measured, while a third split of the same file covered
it and was never asked again.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import units as U

RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "units.py")
F = "tests/browser/test_switch_offer.py"
IDS = [F + "::test_a", F + "::test_b", F + "::test_c"]


@pytest.fixture
def collected(monkeypatch):
    """A file whose collection the test controls, so "the file grew" is a one-line change."""
    box = {"ids": list(IDS)}

    def nodes(path):
        return list(box["ids"]) if path == F else []

    monkeypatch.setattr(U, "_nodes", nodes)
    monkeypatch.setattr(U, "_collected", lambda state, path: len(box["ids"]))
    return box


def test_a_part_owning_half_of_a_file_is_covered_by_its_own_population(collected):
    """The defect itself: this group owns one id, its split ran that id, and it is complete - not stale."""
    known = U.SplitRecord([[IDS[0]]], {F: [IDS[0]]})
    assert U._split_covers({}, [F], known) is True


def test_a_split_that_misses_an_id_it_was_cut_from_is_not_covered(collected):
    known = U.SplitRecord([[IDS[0]], [IDS[1]]], {F: list(IDS)})
    assert U._split_covers({}, [F], known) is False


def test_the_whole_file_in_one_part_covers_it(collected):
    known = U.SplitRecord([[F]], {F: list(IDS)})
    assert U._split_covers({}, [F], known) is True


def test_a_group_that_gains_an_id_makes_its_split_stale(collected):
    known = U.SplitRecord([[IDS[0]], [IDS[1], IDS[2]]], {F: list(IDS)})
    assert U._split_stale({}, [F], known) is False
    collected["ids"] = list(IDS) + [F + "::test_new"]
    # still covered for what it was cut from, and now stale: invalidated, not looped
    assert U._split_covers({}, [F], known) is True
    assert U._split_stale({}, [F], known) is True


def test_shard_plan_reaches_stale_split_and_then_runs_the_parts(collected):
    """The real path, not a hand-planted record: a group's file gains an id, the split is invalidated, the
    re-cut starts from the current ids, and the next look at it is the parts rather than a whole-file retry."""
    key = "tree-0123456789ab"
    known = U.SplitRecord([[IDS[0]], [IDS[1], IDS[2]]], {F: list(IDS)})
    state = {"head": key, "shards": {key: {}}, "split": {U._key([F]): known}}
    assert U.shard_plan(state, key, [F], 80) == "kids"

    collected["ids"] = list(IDS) + [F + "::test_new"]
    assert U.shard_plan(state, key, [F], 80) == "stale-split"

    # what the loop does with that verdict: re-cut from the current ids and record the new population
    ids = U._group_population(state, [F])
    state["split"][U._key([F])] = U.SplitRecord([[ids[F][0]], ids[F][1:]], ids)
    assert U.shard_plan(state, key, [F], 80) == "kids"


def test_an_old_record_with_no_population_is_stale_not_trusted(collected):
    """The one place a bare list is the correct subject: a record written before the population was stored."""
    assert U._split_stale({}, [F], [[IDS[0]], [IDS[1], IDS[2]]]) is True


def test_a_record_read_off_disk_is_the_class_not_a_dict(collected):
    """The JSON shape is the loader's subject, and it must come back as the class the runner holds."""
    raw = {"kids": [[IDS[0]], [IDS[1], IDS[2]]], "ids": {F: list(IDS)}}
    rec = U.SplitRecord.from_json(raw)
    assert isinstance(rec, U.SplitRecord)
    assert U._split_covers({}, [F], rec) is True
    assert U._split_stale({}, [F], rec) is False


def test_a_split_record_refuses_to_be_iterated():
    """The shape is the guard, and this documents it.

    A dict would yield "kids" and "ids" to `for part in record`, and a key handed to the runner as a group is a
    one-character file: the first browser window after the shape changed spent itself collecting the file "i"
    and reported "collection could not say how many tests i holds - 0 ran". The record is a class now, so that
    mistake raises at the moment it is written instead of three windows later.
    """
    rec = U.SplitRecord([[IDS[0]]], {F: [IDS[0]]})
    assert rec.parts == [[IDS[0]]]
    assert rec.population == {F: [IDS[0]]}
    with pytest.raises(TypeError):
        for _part in rec:
            pass
    with pytest.raises(TypeError):
        len(rec)


def test_a_record_survives_a_round_trip_through_the_state_file(tmp_path, collected):
    """What is written is what is read: the class becomes JSON and comes back as the class."""
    state = {"split": {U._key([F]): U.SplitRecord([[IDS[0]], [IDS[1], IDS[2]]], {F: list(IDS)})}}
    path = tmp_path / "state.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, default=U._json_default)
    raw = json.loads(path.read_text())
    back = U.SplitRecord.from_json(raw["split"][U._key([F])])
    assert back.parts == [[IDS[0]], [IDS[1], IDS[2]]]
    assert back.population == {F: list(IDS)}
    assert U._split_covers({}, [F], back) is True


def test_the_shard_green_rule_reads_a_record_without_iterating_it(collected):
    """The guard found this one at 18:11 on the real gate: `_group_green` bound the record and asked bool() of
    it, so the run died with a TypeError in the middle of the browser gate instead of reporting a shard. A crash
    is better than a file called "i", and this pins the consumer that crashed."""
    key = "tree-0123456789ab"
    rec = U.SplitRecord([[IDS[0]], [IDS[1], IDS[2]]], {F: list(IDS)})
    state = {"head": key, "shards": {key: {}}, "split": {U._key([F]): rec}}
    assert U._group_green(state, key, [F]) is False


def test_shard_plan_never_asks_a_record_for_its_truth(collected):
    """The guard found this twice in the real gate: `if known` on a record raises. shard_plan holds records, so
    it must ask `is not None`. Measured 2026-12-10 at 19:31, after thirty minutes of browser measurement."""
    key = "tree-0123456789ab"
    rec = U.SplitRecord([[IDS[0]], [IDS[1], IDS[2]]], {F: list(IDS)})
    state = {"head": key, "shards": {key: {}}, "split": {U._key([F]): rec}}
    assert U.shard_plan(state, key, [F], 80) in ("kids", "stale-split", "drop-split")
    empty = {"head": key, "shards": {key: {}}, "split": {}}
    assert U.shard_plan(empty, key, [F], 80) == "whole"
