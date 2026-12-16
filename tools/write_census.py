"""Every write site in the app, counted once, with what stands above it.

The table in docs/VERIFICATION.md was built by hand on 2026-12-16 and by the end of that day it was already wrong:
five guards had been added and it still said what it said in the morning. This is the count done from the source
instead, so the number in the doc can be checked rather than trusted.

A site is one call to a write primitive. It is attributed to the innermost function that contains it - a write
inside a nested worker belongs to that worker, not also to the handler that defines it - and then marked by what
can catch a failure:

  local   a try/except inside that function encloses the call
  above   no local try, but a function that calls it (one level up the call graph, by name) has one
  none    nothing between the write and the top

Usage: python tools/write_census.py [--json]
"""
import ast
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WRITE_CALLS = {"atomic.write_text", "atomic.write_json", "atomic.copy", "json.dump", "os.replace",
               "os.makedirs", "os.remove", "os.rename", "shutil.copy", "shutil.copyfile"}
DESTRUCTIVE = {"os.remove", "os.rename", "os.replace", "shutil.copy", "shutil.copyfile"}


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _funcs(tree):
    """Every function, innermost-attributed: a nested def's body belongs to the nested def."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append(node)
    return out


def _guarded_in(fn):
    calls = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and _dotted(node.func) in WRITE_CALLS:
            calls.append(node)
    marked = []
    for call in calls:
        inside = False
        for t in [t for t in ast.walk(fn) if isinstance(t, ast.Try)]:
            if any(call is d for b in t.body for d in ast.walk(b)):
                inside = True
                break
        marked.append((call, inside))
    return marked


def census():
    files = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "gexocreator", "**", "*.py"), recursive=True)):
        rel = os.path.relpath(path, ROOT)
        tree = ast.parse(open(path, encoding="utf-8").read())
        # a call belongs to the innermost function that contains it
        owners = {}
        for fn in _funcs(tree):
            for call, inside in _guarded_in(fn):
                for d in ast.walk(call):
                    owners.setdefault(id(d), fn)
        rows = []
        for fn in _funcs(tree):
            for call, inside in _guarded_in(fn):
                # skip a call already claimed by a nested function
                inner = [f for f in _funcs(fn) if f is not fn and any(
                    call is c for c, _ in _guarded_in(f))]
                if inner:
                    continue
                rows.append({"function": fn.name, "line": call.lineno, "call": _dotted(call.func),
                             "local": inside, "destructive": _dotted(call.func) in DESTRUCTIVE})
        if rows:
            files[rel] = rows
    # "above": a caller function has a local try
    guarded_names = {f"{rel}:{r['function']}" for rel, rows in files.items() for r in rows if r["local"]}
    for rel, rows in files.items():
        src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        tree = ast.parse(src)
        callers = {}
        for fn in _funcs(tree):
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    name = _dotted(node.func).split(".")[-1]
                    callers.setdefault(name, set()).add(fn.name)
        for r in rows:
            if r["local"]:
                r["guard"] = "local"
                continue
            ups = callers.get(r["function"], set())
            r["guard"] = "above" if any(f"{rel}:{u}" in guarded_names for u in ups) else "none"
    return files


def main():
    files = census()
    total = sum(len(v) for v in files.values())
    by = {"local": 0, "above": 0, "none": 0}
    for rows in files.values():
        for r in rows:
            by[r["guard"]] += 1
    if "--json" in sys.argv:
        print(json.dumps({"files": files, "total": total, "by_guard": by}, indent=2))
        return 0
    for rel, rows in sorted(files.items(), key=lambda kv: -len(kv[1])):
        print(f"{rel:38s} sites={len(rows):2d} " + " ".join(
            f"{g}={sum(1 for r in rows if r['guard'] == g)}" for g in ("local", "above", "none")))
        for r in rows:
            if r["guard"] == "none":
                print(f"    UNGUARDED {r['function']}:{r['line']} {r['call']}"
                      + (" (destructive)" if r["destructive"] else ""))
    print(f"TOTAL files={len(files)} sites={total} local={by['local']} above={by['above']} none={by['none']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
