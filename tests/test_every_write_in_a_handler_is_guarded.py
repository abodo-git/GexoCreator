"""Every write inside a surface with nobody above it is guarded, and the count comes from the code.

Five chunks on 2026-12-15 were the same defect in five places: a write that failed raised out of a click handler
or the background ticker, both of which swallow it, so the screen said nothing (or said "Done") while the disk
held the old state. The fix was applied one handler family at a time. This is the guard that counts the
population instead: it reads the source, finds every write primitive, and fails when one sits in a handler or the
ticker without a try that catches it.

The two surfaces: gexocreator/ui/app.py (a Flet click handler that raises shows the user nothing) and
gexocreator/publish/scheduler.py (the ticker wraps run_due in `except Exception: pass`). Everywhere else an
exception has a caller that reports it - publish() and the pipeline are wrapped by act() and by run_due's own
per-item try - so the population is those two files, and a new write site in either cannot arrive unguarded.

The allowlist is not a place to hide: an entry says which site and why it cannot fail on a read-only home.
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SURFACES = ["gexocreator/ui/app.py", "gexocreator/publish/scheduler.py"]

WRITE_CALLS = {"atomic.write_text", "atomic.write_json", "atomic.copy", "json.dump", "os.replace",
               "os.makedirs", "os.remove", "os.rename", "shutil.copy", "shutil.copyfile"}

# (file, function) -> why it is safe without a local guard inside it
ALLOWED = {
    # the queue's own writer: every caller guards it - ui/app.py's sched() catches OSError around add(), and
    # run_due guards both of its own _save calls (write-ahead and result). A guard inside _save could only
    # swallow the failure before those callers can say anything about it.
    ("gexocreator/publish/scheduler.py", "_save"): "the queue writer; its callers guard it",
    # duplicate_project's only caller in the app is dup(), which catches OSError and shows friendly(ex) - the
    # copy is a function of its own so a caller can decide what a failed copy means.
    ("gexocreator/ui/app.py", "duplicate_project"): "its caller dup() catches OSError and says so",
}


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _catches_os_error(handler):
    t = handler.type
    if t is None:
        return True                                   # bare except
    names = []
    if isinstance(t, ast.Tuple):
        names = [_dotted(e) for e in t.elts]
    else:
        names = [_dotted(t)]
    return any(n in ("OSError", "Exception", "BaseException", "IOError", "EnvironmentError") for n in names)


def write_sites(path):
    """(function name, lineno, dotted call) for every write primitive in the file."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = []

    def walk(node, func, guarded):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(child, child.name, guarded)
                continue
            g = guarded
            if isinstance(child, ast.Try):
                g = guarded or any(_catches_os_error(h) for h in child.handlers)
            if isinstance(child, ast.Call):
                name = _dotted(child.func)
                if name in WRITE_CALLS or (name.endswith(".save") and name.startswith("img")):
                    out.append((func, child.lineno, name, guarded))
            walk(child, func, g)

    walk(tree, "<module>", False)
    return out


def test_the_scan_finds_the_writes_at_all():
    """A guard that finds nothing passes everything."""
    total = sum(len(write_sites(os.path.join(ROOT, s))) for s in SURFACES)
    assert total >= 5, f"the scan found {total} write sites, so it is not looking at the code"


def test_every_write_in_a_handler_or_the_ticker_is_guarded():
    unguarded = []
    for s in SURFACES:
        for func, line, name, guarded in write_sites(os.path.join(ROOT, s)):
            if guarded or (s, func) in ALLOWED:
                continue
            unguarded.append(f"{s}:{line} {func}() calls {name} with no try that catches OSError")
    assert not unguarded, "writes that can fail with nobody above them:\n  " + "\n  ".join(unguarded)
