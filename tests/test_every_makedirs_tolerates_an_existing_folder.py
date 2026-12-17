"""Every folder the app creates must tolerate the folder already being there.

The create-only sites in the write population cannot lose work, but one shape of them can fail a person's run
for nothing: `os.makedirs(path)` without `exist_ok=True` raises FileExistsError the second time, so the app
works once on a fresh machine and refuses on the same machine afterwards - or on any folder the user already
had. That is not a wrong write, it is a write that only works once.

Read from the source, like the handler guard, so a new one cannot arrive unchecked.
"""
import ast
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _makedirs_without_exist_ok():
    bad = []
    for path in sorted(glob.glob(os.path.join(ROOT, "gexocreator", "**", "*.py"), recursive=True)):
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name != "makedirs":
                continue
            ok = any(k.arg == "exist_ok" and isinstance(k.value, ast.Constant) and k.value.value is True
                     for k in node.keywords)
            if not ok:
                bad.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}")
    return bad


def test_every_makedirs_tolerates_an_existing_folder():
    bad = _makedirs_without_exist_ok()
    assert not bad, ("these create a folder that must not already exist, so a second run - or a folder the "
                     "user already had - fails for no reason:\n  " + "\n  ".join(bad))


def test_the_guard_can_see_the_calls_at_all():
    """A scan that finds nothing would pass the test above while checking nothing."""
    found = 0
    for path in glob.glob(os.path.join(ROOT, "gexocreator", "**", "*.py"), recursive=True):
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                if (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")) == "makedirs":
                    found += 1
    assert found >= 10, f"the scan found only {found} makedirs calls; it is not reading the tree"
