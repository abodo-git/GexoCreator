"""Every key in settings.json, and which of them are facts about the API key.

The defect this guards against: a fact the app learned *from a key* - which models it serves,
how much of today it has spent, the daily cap of each model - stayed in settings.json when a
different key replaced it, so the app made claims about a key it had never measured. Four of
them were found and cleared one at a time, each one its own defect.

A list of four is honest only while something checks it in both directions: a new key written
to settings.json must be classified before it can land, and every key classified as a fact
about the API key must be dropped when the key changes. Otherwise the fifth one arrives in a
month as a new defect with the same shape.

The keys are read from the source rather than from a copy of it: the writers are the functions
that bind a dict from config.load_settings() and then assign, update or pop on that dict. That
is how every writer in the app works today. A writer that builds its settings dict from
nothing and saves it would slip past this check - it is named here so the next person does not
mistake this for a proof it cannot give.
"""
from __future__ import annotations

import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1] / "gexocreator"

# key -> why it is or is not a fact about the API key.
CLASSIFIED = {
    # the person's own choices and addresses: true whatever key is in the box
    "ui_lang": "the language he reads the app in",
    "logo_path": "a file on his disk",
    "host_url": "the address he publishes to",
    "text_model": "the model he pinned; a name, not a measurement of a key",
    "tts_model": "the voice he pinned; a name, not a measurement of a key",
    # learned by spending requests with one key: false the moment another key is in the box
    "text_ok": "the models Test key found this key serves",
    "tts_ok": "the voices Test key found this key serves",
    "tts_bench": "the day this key's voice ran out, learned from its own refusal",
    "tts_caps": "each model's daily cap, learned from this key's refusal",
}

ABOUT_THE_KEY = {"text_ok", "tts_ok", "tts_bench", "tts_caps"}


def _settings_dict_names(func: ast.AST) -> set:
    """Names in this function bound from config.load_settings()."""
    names = set()
    for node in ast.walk(func):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            fname = getattr(node.value.func, "attr", getattr(node.value.func, "id", ""))
            if fname == "load_settings":
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        names.add(t.id)
    return names


def _keys_touched(func: ast.AST, names: set) -> set:
    """Keys assigned, updated or popped on one of those dicts."""
    out = set()
    for node in ast.walk(func):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                    if (isinstance(x, ast.Subscript) and isinstance(x.value, ast.Name)
                            and x.value.id in names and isinstance(x.slice, ast.Constant)
                            and isinstance(x.slice.value, str)):
                        out.add(x.slice.value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id in names):
            if node.func.attr == "pop" and node.args and isinstance(node.args[0], ast.Constant):
                out.add(node.args[0].value)
            if (node.func.attr == "update" and node.args
                    and isinstance(node.args[0], ast.Dict)):
                for k in node.args[0].keys:
                    if isinstance(k, ast.Constant):
                        out.add(k.value)
    return out


def _own_nodes(func: ast.AST):
    """Nodes of this function, without descending into functions defined inside it."""
    for node in ast.iter_child_nodes(func):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        yield node
        for sub in ast.walk(node):
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            yield sub


def _functions(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _written_keys() -> dict:
    """key -> the places that write it, across the app."""
    found = {}
    for f in sorted(ROOT.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for func in _functions(tree):
            names = _settings_dict_names(func)
            if not names:
                continue
            for k in _keys_touched(func, names):
                found.setdefault(k, set()).add(f"{f.relative_to(ROOT)}:{func.name}")
        # the defaults a missing settings.json starts from are keys too
        for func in _functions(tree):
            if func.name != "load_settings":
                continue
            for node in ast.walk(func):
                if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant):
                            found.setdefault(k.value, set()).add(f"{f.relative_to(ROOT)}:default")
        # a dict saved without ever being loaded
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "save_settings" and node.args
                    and isinstance(node.args[0], ast.Dict)):
                for k in node.args[0].keys:
                    if isinstance(k, ast.Constant):
                        found.setdefault(k.value, set()).add(f"{f.relative_to(ROOT)}:literal")
    return found


def test_every_settings_key_is_classified_as_a_fact_about_the_key_or_not():
    written = _written_keys()
    assert written, "no settings writer found - this check is looking at nothing"
    unclassified = sorted(set(written) - set(CLASSIFIED))
    assert not unclassified, (
        "settings.json gains a key that nobody said is a fact about the API key or not: "
        + ", ".join(f"{k} (written by {', '.join(sorted(written[k]))})" for k in unclassified)
        + ". Classify it in CLASSIFIED: if it was learned by spending requests with a key it is "
          "a fact about that key, and it must also be popped where the key changes.")
    gone = sorted(set(CLASSIFIED) - set(written))
    assert not gone, (
        "CLASSIFIED names keys nothing writes any more: " + ", ".join(gone)
        + ". Drop them from the table in the commit that drops the key.")


def test_every_fact_about_the_key_is_dropped_when_the_key_changes():
    """The four defects, and the fifth, are all this: a fact about a key that outlived it."""
    places = []
    for f in sorted(ROOT.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for func in _functions(tree):
            sets_key = any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == "set_secret" and n.args
                and isinstance(n.args[0], ast.Constant) and n.args[0].value == "gemini_key"
                for n in _own_nodes(func))
            if not sets_key:
                continue
            names = _settings_dict_names(func)
            popped = {n.args[0].value for n in ast.walk(func)
                      if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                      and n.func.attr == "pop" and n.args
                      and isinstance(n.func.value, ast.Name) and n.func.value.id in names
                      and isinstance(n.args[0], ast.Constant)}
            places.append((f"{f.relative_to(ROOT)}:{func.name}", popped))
    assert places, "nothing stores a new gemini key any more - this check is looking at nothing"
    for where, popped in places:
        kept = sorted(ABOUT_THE_KEY - popped)
        assert not kept, (
            f"{where} stores a new key but leaves {', '.join(kept)} behind: those were measured "
            "with the key that just left, so the app would make claims about a key it never "
            "measured. Pop them where the key changes, and forget any copy held in memory.")
