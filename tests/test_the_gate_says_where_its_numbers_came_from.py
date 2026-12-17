"""Every gate line says how many costs were reused from the store and how many were measured here.

A measurement reused from .measure-store.json is a real measurement of these bytes on this machine, but it was not
taken in this run. A line that presents it as one is the instrument lying: a green built on reused numbers and a
green built on fresh ones are both green, and the difference is what tells a person whether a slow run was slow
because the code got slower or because the store had nothing to give. Measured 2026-12-17: the gate spent seven
minutes sizing 50 browser files - every one of them re-measured because harness.py had changed - and the line said
nothing about where any of the numbers came from.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tree(tmp_path, names=("test_one.py", "test_two.py")):
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / ".units-state").mkdir()
    for n in names:
        (root / "tests" / n).write_text("def test_x():\n    assert True\n", encoding="utf-8")
    return root


def test_the_counts_separate_reused_from_fresh(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    u._store_write("tests/test_one.py", 12.5, u._hash("tests/test_one.py"))

    state = u._load()
    state["durations"]["tests/test_two.py"] = {"seconds": 3.0, "hash": u._hash("tests/test_two.py")}

    reused, fresh = u._measure_provenance(state)
    assert (reused, fresh) == (1, 1), f"reused={reused} fresh={fresh}: {state['durations']}"


def test_the_line_says_both_numbers(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    u._store_write("tests/test_one.py", 12.5, u._hash("tests/test_one.py"))
    state = u._load()
    state["durations"]["tests/test_two.py"] = {"seconds": 3.0, "hash": u._hash("tests/test_two.py")}

    line = u._measure_line(state)
    assert "1 reused" in line and "1 fresh" in line, line


def test_a_file_that_is_still_unmeasured_is_not_counted_as_either(tmp_path, monkeypatch):
    """A cost nobody has taken is not a reused one and not a fresh one: counting it as fresh would report a
    measurement the run never made."""
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    state = u._load()
    state["durations"]["tests/test_two.py"] = {"seconds": 3.0, "hash": "not-the-bytes"}
    reused, fresh = u._measure_provenance(state)
    assert (reused, fresh) == (0, 0), f"reused={reused} fresh={fresh}"
