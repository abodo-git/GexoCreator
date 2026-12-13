"""A measurement belongs to the bytes it measured, not to the tree that happened to contain them.

The per-tree record threw every measurement away whenever the tree key moved, and the key covers every tracked
file - so editing the runner itself, or one unrelated test, sent the whole browser suite back through twenty
minutes of measurement before a shard could run. Measured 2026-12-13: two windows ended mid-measurement and
the gate had not started. These tests pin the store that fixes it, in both directions: the same bytes are
reused, different bytes are not.
"""
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tree(tmp_path):
    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / ".units-state").mkdir()
    (root / "tests" / "test_one.py").write_text("def test_one():\n    assert True\n", encoding="utf-8")
    return root


def test_a_measurement_is_reused_when_the_bytes_are_the_same(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    path = "tests/test_one.py"
    u._store_write(path, 12.5, u._hash(path))

    state = u._load()
    rec = state["durations"][path]
    assert rec["seconds"] == 12.5 and rec["from_store"] is True, rec
    assert state["seeded_from_store"] == 1


def test_a_measurement_is_not_reused_for_bytes_that_changed(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    path = "tests/test_one.py"
    u._store_write(path, 12.5, "a-different-hash")

    state = u._load()
    assert path not in (state.get("durations") or {}), state.get("durations")


def test_the_store_holds_one_entry_per_file(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    path = "tests/test_one.py"
    u._store_write(path, 12.5, u._hash(path))
    u._store_write(path, 3.0, u._hash(path))
    data = json.load(open(tmp_path / "store.json", encoding="utf-8"))
    assert list(data) == [path] and data[path]["seconds"] == 3.0, data


def test_the_store_is_not_part_of_the_tree_key(tmp_path):
    """Writing a measurement must not move the key of the tree it was measured on."""
    u = runner()
    assert u._ignored(".measure-store.json")


def test_a_measurement_from_another_environment_is_not_reused(tmp_path, monkeypatch):
    """The same bytes on another browser, python or machine are a different number, not this one."""
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    monkeypatch.setattr(u, "STATE", str(root / ".units-state" / "tree-new.json"))
    path = "tests/test_one.py"
    u._store_write(path, 12.5, u._hash(path), env="py3.9.1+x86_64+chrome100.0.0.1")

    state = u._load()
    assert path not in (state.get("durations") or {}), state.get("durations")


def test_the_store_records_where_the_measurement_was_taken(tmp_path, monkeypatch):
    u = runner()
    root = _tree(tmp_path)
    monkeypatch.setattr(u, "ROOT", str(root))
    monkeypatch.setattr(u, "_store_path", lambda: str(tmp_path / "store.json"))
    path = "tests/test_one.py"
    u._store_write(path, 12.5, u._hash(path))
    data = json.load(open(tmp_path / "store.json", encoding="utf-8"))
    assert data[path]["env"] == u._env_signature(), data[path]
    assert data[path]["env"].startswith("py"), data[path]


def test_the_environment_names_the_browser_when_there_is_one():
    """A browser measurement is a measurement of that browser; the signature has to say which."""
    u = runner()
    sig = u._env_signature()
    assert "x86_64" in sig or "aarch64" in sig or "unknown" in sig, sig
    if u._chrome_version():
        assert "chrome" in sig, sig
