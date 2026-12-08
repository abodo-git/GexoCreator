"""The runner's closing line has to be the sum of what its shards actually recorded.

The bug this covers: shard results are filed under the commit (`head`), and the totals were read from the
tree key instead. On a tree that had never run, every shard was green and the close line said
"0 passed ... across 3 shards in 0s". A green that counts no tests is worse than a red, so the totals are
checked here against the shards themselves rather than against a number someone once saw.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _units():
    spec = importlib.util.spec_from_file_location("units_runner", ROOT / "tools" / "units.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _state(u, groups, passed):
    head = "27ee173"
    state = {"head": "tree-9bcec00e726b", "split": {}, "shards": {head: {}}}
    for group, n in zip(groups, passed):
        # "expected" is part of the record now: a shard is green only if it ran the number of tests it
        # holds, so a fixture that leaves it out describes a shard that is green by accident
        state["shards"][head][u._key(group)] = {
            "passed": n, "failed": 0, "skipped": 0, "seconds": 91.9, "returncode": 0, "expected": n}
    return state, head


def test_totals_come_from_the_head_the_shards_were_filed_under():
    u = _units()
    groups = [["tests/test_a.py", "tests/test_b.py"], ["tests/test_c.py"]]
    state, head = _state(u, groups, [51, 269])
    total, ran = u._combined(state, head, groups)
    assert ran == 2
    assert total["passed"] == 320, total
    assert total["seconds"] == 183.8, total


def test_a_green_close_line_never_reports_zero_tests_for_work_that_ran():
    u = _units()
    groups = [["tests/test_a.py"], ["tests/test_b.py"], ["tests/test_c.py"]]
    state, head = _state(u, groups, [51, 269, 108])
    total, ran = u._combined(state, head, groups)
    assert ran == len(groups)
    assert total["passed"] == sum(state["shards"][head][u._key(g)]["passed"] for g in groups)
    assert total["passed"] > 0
