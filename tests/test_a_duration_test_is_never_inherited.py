"""A test that asserts how long something takes is never handed a cost measured somewhere else.

The store exists so a new tree does not pay again for bytes that were already measured: it keeps what a file
cost, keyed by the file's bytes and the machine, and a new tree seeds itself from it. That is right for a test
that only has to finish. It is wrong for a test that asserts a duration, because the number the test is about
is then the number the planner handed it - the measurement stops being an observation and becomes the input.
A slow machine would then be told its slowness was inherited, and a fast one could be told a file is cheap
because a different machine found it cheap.

So there is a list, tests/duration_asserting.txt, and a file on it is never seeded: it is measured here or it
is marked unmeasurable here, and the gate line says so. The list is empty today - no test in this repo asserts
a real runtime - and the check below is what keeps it honest when one does: a listed file is never inherited,
and an unlisted file still is, so the exclusion is the difference and not a broken store.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(ROOT, "tests", "duration_asserting.txt")
TARGET = os.path.join(ROOT, "tests", "test_pipefail_rule.py")


def runner():
    spec = importlib.util.spec_from_file_location("units_under_test", os.path.join(ROOT, "tools", "units.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def store_entry(mod, path):
    """What the store holds for a file measured at these exact bytes on this machine."""
    return {"seconds": 12.0, "hash": mod._hash(path), "env": mod._env_signature()}


def seed_with(monkeypatch, tmp_path, entries):
    """Seed a fresh tree from a store holding `entries`, with the list given by the caller."""
    mod = runner()
    listing = tmp_path / "duration_asserting.txt"
    listing.write_text("# test fixture\n" + "".join(f"{e}\n" for e in entries), encoding="utf-8")
    monkeypatch.setattr(mod, "DURATION_TESTS", str(listing), raising=False)
    monkeypatch.setattr(mod, "_store_read", lambda: {p: store_entry(mod, p) for p in entries})
    state = {}
    mod._seed_from_store(state)
    return mod, state


def test_the_list_exists_and_only_names_files_that_exist():
    assert os.path.exists(LIST), "there is no list of duration-asserting tests, so nothing can be excluded"
    with open(LIST, encoding="utf-8") as f:
        lines = [ln.strip() for ln in f]
    names = [ln for ln in lines if ln and not ln.startswith("#")]
    for name in names:
        assert os.path.exists(os.path.join(ROOT, name)), f"the list names a file that is not here: {name}"


def test_the_list_says_what_it_is_for():
    """An empty list with no words is indistinguishable from a list nobody maintains."""
    with open(LIST, encoding="utf-8") as f:
        header = "".join(ln for ln in f if ln.startswith("#"))
    assert "asserts a duration" in header, "the list does not say what belongs on it"
    assert "never inherited" in header, "the list does not say what being on it does"


def test_a_listed_file_is_never_inherited(monkeypatch, tmp_path):
    mod, state = seed_with(monkeypatch, tmp_path, [TARGET])
    assert TARGET not in (state.get("durations") or {}), (
        "a file that asserts a duration was handed a cost measured somewhere else")
    assert TARGET in (state.get("not_inherited") or []), "the exclusion happened but nothing recorded it"


def test_an_unlisted_file_is_still_inherited(monkeypatch, tmp_path):
    """The difference has to be the list, not a store that stopped working."""
    mod, state = seed_with(monkeypatch, tmp_path, [])
    assert TARGET not in (state.get("durations") or {}), "no entries were given, so nothing should be seeded"

    mod2 = runner()
    monkeypatch.setattr(mod2, "DURATION_TESTS", str(tmp_path / "empty.txt"), raising=False)
    (tmp_path / "empty.txt").write_text("# nothing listed\n", encoding="utf-8")
    monkeypatch.setattr(mod2, "_store_read", lambda: {TARGET: store_entry(mod2, TARGET)})
    seeded = {}
    mod2._seed_from_store(seeded)
    assert TARGET in (seeded.get("durations") or {}), "an unlisted file was not seeded, so the store is broken"
    assert not seeded.get("not_inherited"), "an unlisted file was recorded as excluded"


def test_the_measure_line_says_a_file_was_not_inherited(monkeypatch, tmp_path):
    mod, state = seed_with(monkeypatch, tmp_path, [TARGET])
    line = mod._measure_line(state)
    assert "never inherited" in line, f"the gate line does not mention the exclusion: {line!r}"
    assert "1" in line, f"the gate line does not say how many files: {line!r}"


def test_the_check_can_fail_on_the_defect_it_exists_for(monkeypatch, tmp_path):
    """With nothing listed, the same file is inherited - which is the defect, and the assertions above catch it."""
    mod = runner()
    empty = tmp_path / "nothing.txt"
    empty.write_text("# nothing listed\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DURATION_TESTS", str(empty), raising=False)
    monkeypatch.setattr(mod, "_store_read", lambda: {TARGET: store_entry(mod, TARGET)})
    state = {}
    mod._seed_from_store(state)
    assert TARGET in (state.get("durations") or {}), (
        "with an empty list the file was not inherited either, so this file proves nothing about the list")
