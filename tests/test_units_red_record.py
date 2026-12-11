"""A red that was proven stays proven, whatever the next run says.

Measured 2026-12-10: test_the_arabic_spent_voice_card_fits_at_360 went red once in shard 3 part 1, and the
green on the re-run replaced the shard's record - so the assertion, the frame's own text and the only evidence
of the red went with it, and the shard read as a plain pass. A value that outlives the thing it measured is a
lie; so is evidence that a later green can erase.

The record this file pins is append-only and keyed by (tree, test id): a later run ADDS a resolution and never
replaces the evidence.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RED = "tests/browser/test_snackbar_scroll.py::test_a_confirmation_does_not_move_the_page_it_confirms"
GREEN = {"passed": 8, "failed": 0, "skipped": 0, "seconds": 77.1, "returncode": 0, "last": "8 passed in 77.1s"}
RED_REC = {"passed": 7, "failed": 1, "skipped": 0, "seconds": 76.9, "returncode": 1,
           "last": "1 failed, 7 passed in 76.9s",
           "failure": {"test": RED, "message": "AssertionError: the page moved while the confirmation was up"}}


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_red_keeps_its_evidence_after_a_later_green_on_the_same_tree(tmp_path, monkeypatch):
    u = runner()
    monkeypatch.setattr(u, "STATE", str(tmp_path / "state.json"))
    u._record_reds("tree-abc123", "shard 4/18", RED_REC)
    u._record_reds("tree-abc123", "shard 4/18", GREEN)
    rows = u._reds_for("tree-abc123")
    assert [r["kind"] for r in rows] == ["red", "green"], rows
    assert rows[0]["test"] == RED and "the page moved" in rows[0]["message"], rows[0]
    assert rows[1]["passed"] == 8, rows[1]


def test_the_record_the_gate_reads_today_does_not_survive_that(tmp_path):
    """The defect the record above exists for, stated as the mechanism rather than as a story.

    The shard record is a dict keyed by the group: a later run writes the same key and the red's message goes
    with the overwritten value. Nothing in the gate can then say what the red was.
    """
    u = runner()
    key = u._key(["tests/browser/test_snackbar_scroll.py"])
    store = {key: RED_REC}
    store[key] = GREEN
    assert "failure" not in store[key], "the shard record kept the red - then this file is not needed"


def test_the_record_is_append_only_across_writes(tmp_path, monkeypatch):
    u = runner()
    monkeypatch.setattr(u, "STATE", str(tmp_path / "state.json"))
    for i in range(3):
        u._record_reds("tree-abc123", f"shard {i}", RED_REC)
    path = u._reds_path()
    with open(path, encoding="utf-8") as fh:
        assert len([ln for ln in fh if ln.strip()]) == 3


def test_a_red_for_another_tree_is_not_this_trees_evidence(tmp_path, monkeypatch):
    u = runner()
    monkeypatch.setattr(u, "STATE", str(tmp_path / "state.json"))
    u._record_reds("tree-one", "shard 4/18", RED_REC)
    u._record_reds("tree-two", "shard 4/18", GREEN)
    assert [r["kind"] for r in u._reds_for("tree-one")] == ["red"]
    assert [r["kind"] for r in u._reds_for("tree-two")] == ["green"]
