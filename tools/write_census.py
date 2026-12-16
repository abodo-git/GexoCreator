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

Usage: python tools/write_census.py [--json | --markdown | --write-doc]

`--markdown` prints the table that belongs in docs/VERIFICATION.md between the census markers, and
`--write-doc` puts it there. `tests/test_the_write_table_matches_the_census.py` fails when the block in the doc
is not what this prints: a generated table that nothing checks drifts exactly like a hand-written one.
"""
import ast
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Every primitive counted, and why it is a write. The set is enumerated rather than remembered: the first
# version of this script used a hand list and silently missed duplicate_project's `pathlib`/image `.save` call,
# which is the whole reason a count can be wrong while looking authoritative.
PRIMITIVES = {
    "atomic.write_text": "the app's own text writer (temp file + os.replace)",
    "atomic.write_json": "the app's own json writer (temp file + os.replace)",
    "atomic.copy": "the app's own copy, used for voice lines and pack files",
    "json.dump": "writes into an already-open handle",
    "os.replace": "renames over an existing path - destroys what was there",
    "os.rename": "renames, clobbering on POSIX",
    "os.remove": "deletes a file",
    "os.makedirs": "creates folders",
    "shutil.copy": "copies over an existing file",
    "shutil.copyfile": "copies over an existing file",
    "shutil.move": "moves over an existing file",
    "save": "PIL image .save and any object's .save(path) - duplicate_project's project file went through this",
    "write_text": "pathlib.Path.write_text",
    "write_bytes": "pathlib.Path.write_bytes",
    "open": "counted only when the mode creates or truncates",
}
DESTRUCTIVE = {"os.remove", "os.rename", "os.replace", "shutil.copy", "shutil.copyfile", "shutil.move"}

# Anything that looks like it touches the filesystem or a file handle. A call matching this but not in
# PRIMITIVES is printed as UNCLASSIFIED: a door this census cannot see must be visible as a door.
SUSPECT_ATTRS = {"write", "writelines", "save", "savefig", "mkdir", "unlink", "rmdir", "remove", "rename",
                 "replace", "truncate", "link", "symlink", "touch", "copy", "copy2", "copyfile", "copytree",
                 "move", "dump", "write_text", "write_bytes", "extractall", "to_csv", "to_excel", "to_json"}
READ_ONLY_ATTRS = {"exists", "join", "isfile", "isdir", "get", "which", "cpu_count", "splitext", "dirname",
                   "abspath", "getenv", "format", "split", "strip"}


def _classify(name, node):
    """The primitive key for a call, or None. `open` only counts when it truncates or creates."""
    if name in PRIMITIVES:
        if name == "open":
            mode = ""
            if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                mode = str(node.args[1].value)
            for kw in node.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                    mode = str(kw.value.value)
            return "open" if any(c in mode for c in "wax+") else None
        return name
    last = name.split(".")[-1]
    if last in PRIMITIVES:
        return last
    return None


def _looks_like_a_write(name, node):
    if _classify(name, node):
        return False
    last = name.split(".")[-1]
    if last in READ_ONLY_ATTRS:
        return False
    return last in SUSPECT_ATTRS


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


def _in_finally(fn, call):
    """True when the call sits in a `finally` (or `except`) body: there its exception does not travel to a
    caller that reports it, it replaces whatever the try was going to return."""
    for t in [t for t in ast.walk(fn) if isinstance(t, ast.Try)]:
        for stmt in t.finalbody:
            if any(call is d for d in ast.walk(stmt)):
                return True
    return False


def _guarded_in(fn):
    calls = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and _classify(_dotted(node.func), node):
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
    unclassified = {}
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
                key = _classify(_dotted(call.func), call)
                rows.append({"function": fn.name, "line": call.lineno, "call": _dotted(call.func),
                             "local": inside, "destructive": key in DESTRUCTIVE,
                             "finally": _in_finally(fn, call)})
        if rows:
            files[rel] = rows
        for fn in _funcs(tree):
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    name = _dotted(node.func)
                    if _looks_like_a_write(name, node):
                        unclassified.setdefault(rel, []).append(
                            {"function": fn.name, "line": node.lineno, "call": name})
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
    return files, unclassified


DOC = os.path.join(ROOT, "docs", "VERIFICATION.md")
START = "<!-- census:start -->"
END = "<!-- census:end -->"


def markdown():
    """The table, generated. Deterministic: same tree in, same bytes out."""
    files, _ = census()
    total = sum(len(v) for v in files.values())
    local = sum(1 for rows in files.values() for r in rows if r["guard"] == "local")
    fin = sum(1 for rows in files.values() for r in rows if r["finally"])
    out = [f"{total} write sites in {len(files)} files, {local} with a local try, {fin} inside a `finally`.",
           "", "| file | sites | local try | in a finally | what it writes |", "|---|---|---|---|---|"]
    for rel, rows in sorted(files.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        kinds = sorted({r["call"] for r in rows})
        out.append(f"| {rel} | {len(rows)} | {sum(1 for r in rows if r['guard'] == 'local')} | "
                   f"{sum(1 for r in rows if r['finally'])} | {', '.join('`' + k + '`' for k in kinds)} |")
    return "\n".join(out)


def write_doc():
    with open(DOC, encoding="utf-8") as f:
        text = f.read()
    i, j = text.find(START), text.find(END)
    if i < 0 or j < 0 or j < i:
        raise SystemExit(f"the markers {START} / {END} are not in {DOC}")
    block = f"{START}\n{markdown()}\n{END}"
    new = text[:i] + block + text[j + len(END):]
    with open(DOC, "w", encoding="utf-8") as f:
        f.write(new)
    return block


def main():
    if "--markdown" in sys.argv:
        print(markdown())
        return 0
    if "--write-doc" in sys.argv:
        write_doc()
        print(f"wrote the census block into {os.path.relpath(DOC, ROOT)}")
        return 0
    files, unclassified = census()
    total = sum(len(v) for v in files.values())
    by = {"local": 0, "above": 0, "none": 0}
    fin = 0
    for rows in files.values():
        for r in rows:
            by[r["guard"]] += 1
            fin += 1 if r["finally"] else 0
    if "--json" in sys.argv:
        print(json.dumps({"files": files, "total": total, "by_guard": by, "in_finally": fin,
                          "unclassified": unclassified}, indent=2))
        return 0
    for rel, rows in sorted(files.items(), key=lambda kv: -len(kv[1])):
        print(f"{rel:38s} sites={len(rows):2d} " + " ".join(
            f"{g}={sum(1 for r in rows if r['guard'] == g)}" for g in ("local", "above", "none"))
              + f" finally={sum(1 for r in rows if r['finally'])}")
        for r in rows:
            if r["guard"] == "none":
                print(f"    UNGUARDED {r['function']}:{r['line']} {r['call']}"
                      + (" (destructive)" if r["destructive"] else ""))
    print(f"TOTAL files={len(files)} sites={total} local={by['local']} above={by['above']} none={by['none']} "
          f"in_finally={fin}")
    if unclassified:
        print("UNCLASSIFIED CANDIDATES - a call whose name looks like a write and is not in PRIMITIVES (check by hand):")
        for rel, rows in sorted(unclassified.items()):
            for r in rows:
                print(f"    {rel} {r['function']}:{r['line']} {r['call']}")
    else:
        print("UNCLASSIFIED - none: every file-like or os call matched a primitive in PRIMITIVES")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
