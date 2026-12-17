"""Run the unit suite in shards that each finish inside one command window.

The whole suite takes several minutes here, which is longer than a single tool call allows, so a "full pass"
was never something anyone could watch end - and a suite nobody watches finish will eventually hide a failure
behind a timeout. This runs it a shard at a time, records each shard's result against the commit it ran on,
and prints one combined line when the last shard of that commit is green.

    python tools/units.py plan      show the shards and their measured cost
    python tools/units.py run       run as many unfinished shards as fit the budget, then report
    python tools/units.py run --budget 100
    python tools/units.py status    the combined line, or what is still missing
    python tools/units.py reset     forget every recorded result

A shard counts only for the commit it ran on: change the tree and the shards are stale, which is the point.
"""
from __future__ import annotations

import atexit
from datetime import date
import glob
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, ".units-state.json")
STATE_DIR = ".units-state"          # one file per tree, named by the tree key
BROWSER_STATE_DIR = ".browser-state"


def _state_path(key, browser=False):
    """The state file for one tree, named by that tree's key.

    It used to be one file carrying a `head` field that was meant to hold the tree key, and the loop read the
    filing key from that field - which nothing ever updated. Measured 2026-12-10: .browser-state.json held
    head=tree-eb16f676112e (the previous commit) while the tree running was tree-514cda0d6033, so every result
    was filed under a tree that was not the one running, and a green could be read for a tree nobody measured.
    A field can go stale; a path cannot. The key is the file's name now and `_load` derives the display value
    from that name, so there is no second copy left to drift.
    """
    d = BROWSER_STATE_DIR if browser else STATE_DIR
    os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    return os.path.join(ROOT, d, key + ".json")
GLOB = "test_*.py"          # which suite: the unit files by default, the browser files with --browser
SHARD_SECONDS = 100         # what one shard is aimed at, comfortably inside a 120 s call
SHARD_TIMEOUT = 95          # the most a shard is ever allowed, whatever window it was given
WINDOW_CLEANUP = 2          # seconds held back after a shard for saving its result and printing the plan
MIN_SHARD = 20              # below this a shard cannot honestly run one file, so it is not started
                            # the call cap here is 120 s: a shard that timed out at 112 left no room for
                            # the summary, so the whole call looked empty.
WINDOW = 110                # seconds this call has, minus what the summary needs. --window lowers it.
                            # The shard timeout is derived from it (window - 15) instead of being fixed,
                            # because a shard timeout longer than the window means the window kills the
                            # run mid-shard and the work is thrown away: measured here, that cost a whole
                            # window after every source change and made the browser gate unreachable.
UNKNOWN = 15                # a file with no measured cost yet
GROWTH = 1.35               # a file edited since it was measured is assumed to have grown, not stayed
MEASURE_TIMEOUT = SHARD_TIMEOUT   # a file is measured for exactly as long as a shard may run.
# The biggest measurement THIS window can ever offer, set from --window when the run starts. An unmeasurable
# verdict is compared against it, not against the cap and not against the leftovers of one window: chasing
# the leftovers re-measured the same file every window until its record caught up with a number that moves
# (measured 2026-12-14: 54s, then 75s, on the same file, in two windows that ran no shard).
MEASURE_CEILING = SHARD_TIMEOUT
                            # It used to be 80 against a 95 s cap, so every file between the two was
                            # unmeasurable: recorded "heavy" at the cap, run with no headroom, split on
                            # the first slow cycle. Measured on the browser suite, five files at 83-95 s
                            # split on every pass for exactly that reason.
HEALTHY_SECONDS = 60        # over this, a file is a candidate to split on purpose rather than by surprise.
                            # The line is the cost a file may have and still absorb a machine half again as
                            # slow without reaching the shard cap: 60 x 1.5 = 90, inside 95. A file above it
                            # is not a defect, it is a known quantity that should be named on every pass.
SUMMARY = re.compile(r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) (?:skipped|error[s]?))?")


def _files():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", GLOB))):
        out.append(os.path.relpath(path, ROOT))
    return out


def _head():
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


# What a green is keyed to: the contents of the tree, minus files that cannot change what a test does.
#
# Keying to HEAD meant a one-line docs commit threw away 27 minutes of measured work. Keying to a whitelist
# (tests/, gexocreator/) would be worse in the other direction: a config file, a fixture or a new package
# directory would leave an old green standing, and the gate would be green about code it never ran. So the
# default is "everything counts" and the list below is the only way something stops counting. Every entry is a
# claim that changing that file cannot break a test, and the list is printed with every result so a reviewer
# can see it.
IGNORED = (
    "docs/",              # prose about the code, never read by a test
    ".units-state/",  # the runner's own records, one file per tree
    ".browser-state/",
    ".measure-store.json",   # measurements keyed by the bytes measured, shared across trees
)


def _ignored(path):
    """Docs and a root-level README cannot change what a test does; nothing else gets a pass.

    A blanket "*.md" was the first version and it is a silent-green waiting to happen: the day a template, a
    fixture or a changelog the app reads becomes markdown, behaviour changes and the key does not. Markdown
    under tests/ or inside a package therefore counts, and only the repo root's own notes are excluded.
    """
    if path.startswith("docs/") or path.startswith((".units-state/", ".browser-state/")):
        return True
    if path == ".measure-store.json":
        # the measurements themselves: a file the gate writes cannot be part of the key it is keyed by, or
        # every measurement would move the tree it was taken on and invalidate itself
        return True
    return path.endswith(".md") and "/" not in path


def _tree_key():
    """sha1 over every tracked file that can change what the suite does, path and content."""
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    h = hashlib.sha1()
    for path in sorted(files):
        if _ignored(path):
            continue
        h.update(path.encode())
        try:
            with open(os.path.join(ROOT, path), "rb") as f:
                h.update(hashlib.sha1(f.read()).digest())
        except OSError:
            h.update(b"missing")
    return "tree-" + h.hexdigest()[:12]


def _key_inputs():
    """The (path, sha1) pairs the key is hashed from, sorted: every tracked file not in IGNORED.

    Tracked means `git ls-files`: a new file that is not staged is not in the key, so it cannot move it. That
    is the difference that made a docs-only commit look like it moved the key in a throwaway repo - the test
    staged with `git add -A` and swept in tests/__pycache__/*.pyc, which is tracked, not ignored, and does
    move the key. In a repo with a .gitignore for __pycache__ it cannot happen.
    """
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    out = []
    for path in sorted(files):
        if _ignored(path):
            continue
        try:
            with open(os.path.join(ROOT, path), "rb") as f:
                out.append((path, hashlib.sha1(f.read()).hexdigest()[:12]))
        except OSError:
            out.append((path, "missing"))
    return out


def _key_skipped():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    return [p for p in sorted(files) if _ignored(p)]


def _ignoring():
    return "ignoring docs/, root-level *.md, the two state files"


def runner_preflight():
    """The runner's own tests, before any measurement window.

    A defect in the thing that produces the number must not be discovered by the number's production. Measured
    2026-12-10: a guard added to the split record raised inside `_group_green` after thirty minutes of browser
    measurement, and the fix moved the tree, so the same thirty minutes ran again - the third re-measure of the
    day. Measured 2026-12-14 with the exact command below: 70.0s for 90 tests, not the nine seconds this
    paragraph used to claim - a file wrong about its own cost by a factor of eight is how the shard target
    got small in the first place. 42 of those 70 seconds were two tests in test_units_shard_deferral.py
    that wait on real windows (30.1s and 12.1s); they carry the `slow` marker now, so the cost of this
    check on every new tree is what it says here and not what those two happen to sleep. If one is red,
    nothing else runs.

    A tree with no runner tests of its own (the throwaway trees the smoke tests build) has nothing to check, so
    it runs as before.
    """
    files = sorted(glob.glob(os.path.join(ROOT, "tests", "test_units*.py")))
    if not files:
        # checked-and-green and not-checked must not read the same in a log
        return True, "preflight: no runner tests on this tree, skipped - nothing was checked"
    try:
        # `slow` is excluded here and run by the gate itself: a preflight that spends 46s of a 100s window
        # measuring its own patience leaves nothing to measure the app with. The gate runs every file, so the
        # slow guard is still checked - just not before every single window.
        r = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:randomly", "-m",
                            "not slow"],
                           cwd=ROOT, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return False, f"the runner's own tests did not finish in 300s: {[os.path.basename(f) for f in files]}"
    if r.returncode == 0:
        # checked-and-green must not read like not-checked: the skip line above is distinct and correct, and
        # the green case used to print nothing at all, so a log could not tell the two apart
        return True, (f"preflight: the runner's own tests ran and passed "
                      f"({len(files)} file(s)) - the runner was checked, not assumed")
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-6:]
    return False, "\n".join(tail)


def _load():
    """The record for the tree this state file belongs to, with the tree read off the file's own name.

    `head` is kept because the summary and the shard store are keyed by it, but it is no longer a value anyone
    writes: it comes from the path, so a file copied or carried over cannot claim another tree's results.
    """
    key = os.path.basename(STATE)[: -len(".json")] if STATE.endswith(".json") else None
    try:
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    except Exception:
        state = {"durations": {}, "shards": {}, "head": None}
    state["head"] = key
    seeded = _seed_from_store(state)
    if seeded:
        state["seeded_from_store"] = seeded
    state["split"] = {k: SplitRecord.from_json(v) for k, v in (state.get("split") or {}).items()}
    return state


def _store_path():
    """Where the measurements live, read off ROOT at call time.

    A module-level constant was computed once, from the real repo, so a test that pointed ROOT at a temp tree
    still wrote its measurements into the real store - the same mistake as reading the repo's registrations
    from a test that fabricates its own tree. Measured 2026-12-13: two entries for files that exist only in a
    throwaway tree turned up in the repo's store.
    """
    return os.path.join(ROOT, ".measure-store.json")


def _chrome_version():
    """The browser's own version, read off the binary playwright installed.

    A measurement of a browser test is a measurement of THIS Chrome on THIS machine: the same bytes on a
    different browser build, window size or launch flag produce a different number, and a store that ignores
    that seeds a real measurement taken somewhere else and reports it as if it were taken here.
    """
    patterns = ("/opt/google/chrome/chrome",
                "~/.cache/ms-playwright/chromium-*/chrome-linux/chrome",
                "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux/headless_shell")
    for pattern in patterns:
        for exe in sorted(glob.glob(os.path.expanduser(pattern))):
            try:
                out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15)
            except (OSError, subprocess.SubprocessError):
                continue
            # the version lands on stderr as often as stdout, and a launch warning lands beside it
            text = f"{out.stdout} {out.stderr}"
            found = re.search(r"\b(\d+\.\d+\.\d+\.\d+)\b", text)
            if found:
                return found.group(1)
    return ""


def _env_signature():
    """What the environment contributes to a measurement, so a number can say where it was taken."""
    chrome = _chrome_version()
    parts = [f"py{platform.python_version()}", platform.machine() or "unknown"]
    if chrome:
        parts.append(f"chrome{chrome}")
    return "+".join(parts)


def _measure_provenance(state):
    """How many of this tree's costs were reused from the store, and how many were taken here.

    A reused cost is a real measurement of these bytes on this machine, but it was not taken in this run, and a
    line that presents it as one is the instrument lying. A file whose bytes have moved is neither: nobody has
    measured it yet, so counting it as fresh would report a measurement the run never made.
    """
    reused = fresh = 0
    for path, rec in (state.get("durations") or {}).items():
        if not rec or rec.get("hash") != _hash(path):
            continue
        if rec.get("from_store"):
            reused += 1
        else:
            fresh += 1
    return reused, fresh


def _measure_line(state):
    """The one clause every gate line carries about where its numbers came from.

    A file that asserts a duration is never inherited, so its cost is either taken here or marked
    unmeasurable here. That is a different fact from "reused" and "fresh", and the line says it rather than
    leaving it to be inferred from a count that would look the same either way.
    """
    reused, fresh = _measure_provenance(state)
    line = f"measurements: {reused} reused, {fresh} fresh"
    kept = sorted(set(state.get("not_inherited") or []))
    if kept:
        shown = ", ".join(os.path.basename(p) for p in kept[:3]) + ("..." if len(kept) > 3 else "")
        line += (f"; never inherited: {len(kept)} file(s) that assert a duration, measured here or marked "
                 f"unmeasurable here ({shown})")
    return line


DURATION_TESTS = os.path.join(ROOT, "tests", "duration_asserting.txt")


def _duration_tests():
    """The files whose cost may never be inherited from the store.

    These costs are for balancing shards, not for making claims about performance: a cost may decide where a
    test runs, never be evidence that something is fast. A test that asserts a duration is excluded from
    inheritance and measured fresh here, or marked unmeasurable here - it is never handed a number measured
    on another machine or in another tree, because that number would be the test's own subject. Read off ROOT
    at call time, like the store and the registrations, so a test can point the list somewhere harmless.
    """
    out = set()
    try:
        with open(DURATION_TESTS, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.add(os.path.normpath(line if os.path.isabs(line) else os.path.join(ROOT, line)))
    return out


def _store_read():
    """What a file cost when it was last measured AT THESE EXACT BYTES, whatever tree that was.

    The per-tree record threw a measurement away whenever the tree key moved, and the tree key covers every
    tracked file - so editing the runner itself, or one unrelated test, sent the whole browser suite back
    through twenty minutes of measurement before a single shard could run. Measured 2026-12-13: two windows
    ended mid-measurement and the gate had not started. The bytes are what a measurement is a measurement of,
    so they are the key here; the tree stays the key of the RESULTS, which is where a stale number would
    actually matter.
    """
    try:
        with open(_store_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _store_remember(path, rec):
    """Remember a record - a measurement or a verdict - against these bytes and this machine.

    One entry per file, so the store cannot grow without bound. A verdict is stored here for the same reason a
    measurement is: it was paid for once, and a new tree should not pay again. Measured 2026-12-14: the
    unmeasurable verdict lived only in the per-tree state, so every new tree spent two windows on the same
    file (69s, then 90s at the cap) before the planner was allowed to start."""
    store = _store_read()
    entry = {k: v for k, v in dict(rec).items() if k != "from_store"}
    if entry.get("seconds") is not None:
        entry["seconds"] = round(float(entry["seconds"]), 1)
    entry.setdefault("hash", _hash(path))
    entry.setdefault("env", _env_signature())
    store[path] = entry
    try:
        with open(_store_path(), "w", encoding="utf-8") as f:
            json.dump(store, f, indent=1, sort_keys=True, default=_json_default)
    except OSError:
        pass


def _store_write(path, seconds, digest, env=None):
    """Remember what these bytes cost, and where."""
    _store_remember(path, {"seconds": seconds, "hash": digest, "env": env or _env_signature()})


def _seed_from_store(state):
    """Fill this tree's measurements from the store where the bytes are the ones that were measured.

    Returns how many files were seeded. A seeded record is marked, so the report can say where the number
    came from instead of presenting a measurement of these bytes as a measurement of this run.
    """
    store = _store_read()
    here = _env_signature()
    excluded = _duration_tests()
    seeded = 0
    for path, rec in store.items():
        digest = _hash(path)
        if not rec or rec.get("hash") != digest:
            continue
        if rec.get("env") != here:
            # a number measured on another browser, python or machine is not a number measured here
            continue
        if os.path.normpath(path) in excluded:
            # A test that asserts a duration is never handed a cost measured elsewhere: the number would be
            # its own subject. It is measured here, or marked unmeasurable here, and the gate line says so.
            state.setdefault("not_inherited", []).append(path)
            continue
        have = (state.get("durations") or {}).get(path) or {}
        if have.get("hash") == digest and not have.get("placeholder"):
            continue
        if rec.get("unmeasurable"):
            # A verdict, not a number: it has to arrive as one, or the planner shards the file around a cost
            # no run ever produced. A verdict this tree already holds at least as generous is kept.
            if have.get("unmeasurable") and float(have.get("measured_limit") or 0) >= float(
                    rec.get("measured_limit") or 0):
                continue
            state.setdefault("durations", {})[path] = {
                "seconds": float(rec.get("seconds") or SHARD_TIMEOUT), "hash": digest, "heavy": True,
                "placeholder": True, "unmeasurable": True,
                "measured_limit": rec.get("measured_limit"), "env": rec.get("env"), "from_store": True,
                "key_parts": [list(kp) for kp in _key_parts(path)]}
            seeded += 1
            continue
        state.setdefault("durations", {})[path] = {
            "seconds": float(rec.get("seconds") or UNKNOWN), "hash": digest,
            "key_parts": [list(kp) for kp in _key_parts(path)], "from_store": True}
        seeded += 1
    return seeded


def _save(state):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True, default=_json_default)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _pid_alive(pid):
    """Whether the process that started a window is still there.

    The record is written before the work and cleared only when the work reports, so the reader has to decide
    what a leftover record means - not the writer. A SIGKILLed runner, or one the box drops, runs no handler
    of ours at all: the polite case cannot be the only case. `os.kill(pid, 0)` asks the kernel whether the pid
    answers; a pid that raises is gone.
    """
    try:
        os.kill(int(pid), 0)
    except (OSError, ValueError, TypeError):
        return False
    # A killed window whose parent is gone is reaped by init, but until it is it answers kill(pid, 0) as a
    # zombie - and a refusal that waits for a corpse never ends. Measured 2026-12-14: the window killed at
    # 117s sat as "<defunct>" while the next window was told it was "still running".
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as f:
            state = f.read().rsplit(")", 1)[-1].split()[0]
        if state == "Z":
            return False
    except (OSError, ValueError, IndexError):
        pass
    return True


def _window_line(state, key):
    """The not-run line for a window that started and never reported, or None.

    Three states only: green, red, not-run. A killed window is not-run - it is not a red, and it is not an
    absence, which is what a bare "16 of 18 shards" says. The reason is carried too, because the reason is
    what makes it fixable: still running, killed politely, or gone with no handler having run.
    """
    w = state.get("window") or {}
    if not w:
        return None
    if w.get("status") == "killed":
        why = w.get("reason") or "killed"
    elif _pid_alive(w.get("pid")):
        why = f"still running as pid {w.get('pid')}"
    else:
        why = f"process {w.get('pid')} is gone and recorded no result (SIGKILL, or the box dropped it)"
    tree = w.get("tree")
    where = "" if tree == key else f" on {tree}, which is not this tree"
    return (f"units: the last {w.get('kind')} window started {w.get('started_at')}{where}: {why} - NOT RUN "
            f"(not a red, not an absence)")


def _window_begin(state, kind, key):
    """Say that a window has started, before any work in it, and make a polite kill record itself.

    `timeout` sends SIGTERM. Without a handler the window dies leaving whatever it had written, and the only
    trace is a shard that never appears - indistinguishable from work nobody started. The handler writes the
    reason and prints the line, then leaves by os._exit so atexit cannot erase the record it just wrote.
    """
    held = state.get("window") or {}
    holder = held.get("pid")
    if holder and int(holder) != os.getpid() and _pid_alive(holder):
        # Measured 2026-12-14 on this gate: a command killed at its own cap left the runner alive as an
        # orphan, the next window started on the same state file, and the two ran shard 1/8.1 at once -
        # "the last units window started ...: still running as pid ... - NOT RUN" printed by both, four
        # windows without a shard. Seeing a collision is not refusing one: this returns before writing
        # anything, so the running window's record survives and the refusal costs no measurement.
        print(f"units: refusing to start - the window that started {held.get('started_at')} is still "
              f"running as pid {holder}. Two windows on one state file measure each other's leftovers and "
              f"record NOT RUN for work that did happen; wait for it, or kill it, then run again.",
              flush=True)
        return False
    state["window"] = {"kind": kind, "tree": key, "started_at": _now(), "pid": os.getpid()}

    def killed(signum, frame):
        state["window"]["status"] = "killed"
        state["window"]["reason"] = f"killed by signal {signum}, which is the window's timeout"
        _save(state)
        print(_window_line(state, key), flush=True)
        os._exit(3)

    try:
        signal.signal(signal.SIGTERM, killed)
    except (ValueError, OSError):
        pass
    _save(state)
    return True


def _window_end(_state=None):
    """A window that reported clears its own record. Called through atexit so every exit path clears it.

    It re-reads the file instead of writing back the dict it was handed: the run replaces its own `state` dict
    when it reloads after measuring, and writing the old object back would erase every shard result the new
    one had recorded. Measured on the smoke fixture: shards filed under [] after this was written the obvious
    way.
    """
    state = _load()
    held = (state.get("window") or {}).get("pid")
    if held and int(held) != os.getpid():
        # not this process's record to clear: a window that refused to start exits through here too, and
        # clearing the live window's record would erase the only trace that it was working
        return
    if state.pop("window", None) is not None:
        _save(state)


def _key_parts(path):
    """The files whose bytes a duration for `path` depends on, as (path, sha1) pairs.

    The dependency used to exist only as the combined digest, so a record could not answer what it depended
    on and a docstring had to ask a person to remember to add a new shared helper in the same commit. It is
    data now: every record stores these pairs, so the question is answered by the record rather than by
    whoever wrote it.

    In the key for a browser test: its own bytes, harness.py and conftest.py. Not in the key: the machine's
    speed, the Python and pytest versions, the app under test, and anything else a test imports from outside
    tests/browser/.
    """
    browser = path.startswith(os.path.join("tests", "browser"))
    parts = [path]
    if browser:
        parts += [os.path.join("tests", "browser", n) for n in ("harness.py", "conftest.py")]
    out = []
    for rel in parts:
        try:
            with open(os.path.join(ROOT, rel), "rb") as f:
                out.append((rel, hashlib.sha1(f.read()).hexdigest()[:12]))
        except OSError:
            out.append((rel, "missing"))
    return out


def _hash(path):
    """The combined digest of everything a duration for `path` depends on.

    Computed exactly as it always was - the parts' paths and bytes, in order - so that adding the parts to
    the record as data does not silently invalidate every cost ever measured. The parts themselves are
    available from _key_parts and are what a record now stores, because a digest can tell you a number is
    stale and cannot tell you what made it stale.
    """
    h = hashlib.sha1()
    parts = _key_parts(path)
    if len(parts) > 1:
        for rel, _digest in parts:
            h.update(rel.encode())
            try:
                with open(os.path.join(ROOT, rel), "rb") as f:
                    h.update(f.read())
            except OSError:
                h.update(b"missing")
        return h.hexdigest()[:12]
    try:
        with open(os.path.join(ROOT, path), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:12]
    except OSError:
        return "missing"


def _cost(state, path):
    """What this file is expected to cost, from what it last measured - never from an average.

    The old code stored a group's total divided by the number of files in it, so a 209-second file and a
    9-second one both came out at the mean and the next plan packed the shards from a number that described
    neither. A file whose bytes changed since it was measured is assumed to have grown rather than kept at
    its old cost, because the usual reason a file changes here is that a chunk added cases to it.
    """
    rec = state.get("durations", {}).get(path)
    if not rec:
        return UNKNOWN
    seconds = float(rec.get("seconds") or UNKNOWN)
    return seconds if rec.get("hash") == _hash(path) else seconds * GROWTH


def _shadow_estimate(state, path):
    """What this file would cost at today's measured boot, as an ESTIMATE, deciding nothing.

    measured - boots x boot_at_measure + boots x boot_now. The arithmetic is right; what is not allowed is
    acting on it. An estimate that under-predicts a file's cost sizes a shard too small, the shard times out,
    and whole_failed gets recorded for a file that never failed - the guard would then be lying. So this
    value is stored and printed beside the measurement, never sizes a shard, never decides a fit, and never
    writes an outcome record. If it holds inside a defensible band across real passes it can be promoted with
    a margin; until then it is a line in the report and nothing else.

    Stopping rule: no inference from a value that can arise another way, and an estimate never closes a gate.
    """
    rec = (state.get("durations") or {}).get(path) or {}
    boots, at = rec.get("boots"), rec.get("boot")
    now = _boot_seconds(state)
    if not boots or not at or not now:
        return None
    measured = float(rec.get("seconds") or 0)
    return round(measured - float(boots) * float(at) + float(boots) * float(now), 1)


def _estimate_lines(state):
    """The shadow estimates that differ from the measurement, printed as estimates and nothing more."""
    rows = []
    for path in sorted(state.get("durations") or {}):
        rec = state["durations"][path] or {}
        if rec.get("hash") != _hash(path) or rec.get("placeholder") or rec.get("unmeasurable"):
            continue
        est = _shadow_estimate(state, path)
        if est is None:
            continue
        delta = round(est - float(rec.get("seconds") or 0), 1)
        if abs(delta) >= 2.0:
            rows.append((abs(delta), os.path.basename(path), float(rec["seconds"]), est, rec.get("boots"),
                         rec.get("boot"), _boot_seconds(state)))
    if not rows:
        return None
    rows.sort(reverse=True)
    detail = "; ".join(f"{name} measured {m:.0f}s, estimated {e:.0f}s ({b} boots at {old:.1f}s -> "
                       f"{now:.1f}s)" for _, name, m, e, b, old, now in rows[:6])
    return f"estimate: shadow only, decides nothing - {detail}"


def _provenance(rec):
    """What kind of number this is, in words, for a list that has to read as evidence.

    The heavy list printed test_screens at 95s for a file that actually costs 101.5s, and nothing in the
    line said the 95 was the cap rather than a measurement. Anyone reading that list tomorrow would have
    taken it as the truth, and the only way to find out otherwise was to measure the file by hand. The
    reason the number has the value it has is already stored - the flags are what the runner uses to decide
    whether to trust it - so the list prints it instead of dropping it."""
    if rec.get("unmeasurable"):
        return "unmeasurable, killed at the cap"
    if rec.get("placeholder"):
        if float(rec.get("seconds") or 0) >= SHARD_TIMEOUT:
            return "the cap, not a measurement"
        return "a share of a group, not a measurement"
    return "measured"


def _plan_line(state, groups):
    """The plan's own arithmetic, in the log that shows the plan at work.

    The shard count is a number a reader has to trust. The loads and their sum are the arithmetic that
    produces it, and they lived only in the state file and in docs/VERIFICATION.md, so nothing in a log could
    be checked against anything. Printed once per window, from the plan actually in force.
    """
    if not groups:
        return "plan: none yet - no shard has been sized"
    loads = [sum(_cost(state, f) for f in g) for g in groups]
    files = [f for g in groups for f in g]
    whole = [f for f in files if "::" not in f]
    measured = sum(_cost(state, f) for f in whole)
    # the target IN FORCE, not the constant: the partition is cut for max(20, shard_timeout - 10), and
    # shard_timeout shrinks by what the window already spent on preflight. Measured 2026-12-14: two plans
    # printed "target 100s" on consecutive trees while they were cut for about 85s and about 59s, so the
    # line could not be reconciled with its own counts - 21 shards from 1427.8s, then 28 from 1435.6s.
    target = state.get("groups_target") or SHARD_SECONDS
    return (f"plan: {len(groups)} shard(s) from {len(files)} entr(ies) - loads sum {sum(loads):.1f}s, "
            f"{len(whole)} whole file(s) measured at {measured:.1f}s, target {float(target):.0f}s a shard")


def _heavy(state):
    """The files whose recorded cost is over the healthy line, biggest first, with what the number is.

    A file that measures 94 s against a 95 s cap runs with one second of headroom and splits on the first
    slow cycle, which is the same surprise the measurement limit used to cause. Naming the slow files, with
    their numbers, on every pass turns that surprise into a known quantity: a file on this list is one to
    split on purpose, at a moment someone chose. Each row carries its provenance, because a list of numbers
    that does not say which of them were measured is a list that gets believed for the wrong reason."""
    rows = []
    for f in sorted(state.get("durations") or {}):
        if not os.path.exists(os.path.join(ROOT, f)):
            continue
        rec = (state.get("durations") or {}).get(f) or {}
        if rec.get("hash") != _hash(f):
            continue                  # a measurement of a different version of the file says nothing
        seconds = float(rec.get("seconds") or 0)
        if seconds > HEALTHY_SECONDS:
            rows.append((f, seconds, _provenance(rec)))
    return sorted(rows, key=lambda r: -r[1])


def _heavy_line(state):
    rows = _heavy(state)
    if not rows:
        return f"heavy: none over {HEALTHY_SECONDS:.0f}s"
    detail = ", ".join(f"{os.path.basename(f)} {sec:.0f}s ({prov})" for f, sec, prov in rows)
    return (f"heavy: {detail} - over {HEALTHY_SECONDS:.0f}s, candidates to split on purpose; a file at "
            f"{HEALTHY_SECONDS:.0f}s still fits the {SHARD_TIMEOUT}s cap on a machine "
            f"{SHARD_TIMEOUT / HEALTHY_SECONDS:.1f}x slower")


def _changed_parts(state, path):
    """Which of a file's key parts changed since its record was written, and which of those it does not own.

    A part the file does not own - harness.py, conftest.py - is shared, so a change to it invalidates every
    browser cost at once. Naming the part and counting the files it invalidated is the difference between a
    pass that explains its own cost and one that looks slow for no reason."""
    rec = (state.get("durations") or {}).get(path) or {}
    old = rec.get("key_parts")
    if not old:
        return []                    # written before the parts were stored: no claim about what changed
    now = dict(_key_parts(path))
    return [(rel, rel != path) for rel, digest in old if rel in now and now[rel] != digest]


def _unmeasurable_record(path, limit, split_parts=0, tree=None):
    """What the runner writes when a single-file measurement is killed at the cap.

    It has to answer, a window later, "was this file given a fair window, on this machine?" - so it carries
    the limit it met and the environment it met it in, not only the bytes. `measured_limit` was written here
    from the day the flag existed and read by nothing: a file killed at a 70s window stayed skipped after the
    cap was raised to 130, because its bytes had not changed."""
    return {"seconds": float(SHARD_TIMEOUT), "hash": _hash(path), "heavy": True, "placeholder": True,
            "unmeasurable": True, "measured_limit": round(float(limit), 1), "env": _env_signature(),
            "attempted_at": _now(), "attempted_tree": tree,
            "sizing_basis": "no measurement returned; sized at the cap (when the file is run in split parts, "
                            "their sum is a bound, not a measurement)",
            "split_parts_seen": split_parts or None,
            "key_parts": [list(kp) for kp in _key_parts(path)]}


def _needs_measure(state, path):
    """Whether this file's recorded cost can be trusted for planning.

    A file whose bytes changed has to be measured again: a duration from a different version says nothing.
    So does a cost above the cap: a single-file run is killed at the cap, so nothing that ever really ran can
    be recorded above it - such a record is a placeholder or a share of a group. Measured on the browser
    suite, three files sat at 112 s against a 95 s cap with a fresh hash, were never measured again, and
    split on every pass for the rest of the night.
    A record also carries whether it is a measurement at all. A placeholder - the cap a killed single-file
    measurement leaves, or a share of a group - is flagged as one and re-measured whatever number it holds;
    a real measurement is trusted until its key changes. Comparing the number against the cap instead cannot
    tell the two apart: it lets a placeholder of exactly the cap through forever, and re-measures a file that
    genuinely costs exactly the cap on every pass, forever. The fact is stored, not inferred from a value that
    can arise another way.
    """
    rec = (state.get("durations") or {}).get(path) or {}
    if rec.get("hash") != _hash(path):
        return True
    if rec.get("unmeasurable"):
        # measured once and it did not fit one window. Measuring it again at the same window costs the whole
        # window and learns the same thing, which is what a file recorded as a placeholder above the cap did
        # on every pass: test_screens sat in that loop at 95s a window, so the pass never reached a shard.
        # But the verdict is about a WINDOW and a MACHINE as much as about the bytes. A file killed at 70s
        # because that is all the window had left, or on a box that has since changed, has not been given a
        # fair try - and the record already carries both facts, unread.
        met = rec.get("measured_limit")
        if met is None:
            return True                  # written before the limit was recorded: it cannot say what it met
        if rec.get("env") != _env_signature():
            return True                  # a verdict from another python, browser or machine
        # The fair window is the cap, not whatever this particular window has left after preflight: chasing
        # the leftovers re-measures the same file every window until the record catches up with a number
        # that moves. Measured 2026-12-14: a file killed at 69s was measured again at 90s in the next window
        # for exactly that reason. One attempt at the cap is the try it is owed, and after it the record says
        # a window near the cap was met.
        return float(met) + 5 < float(MEASURE_CEILING)
    if rec.get("placeholder"):
        return True
    # Records written before the flag existed, at a number a measurement cannot produce: a single-file run is
    # killed at the cap, so nothing that finished can be recorded above it. This is not the boundary test that
    # was wrong before - a real cost of exactly the cap is a measurement and is left alone.
    return float(rec.get("seconds") or 0) > SHARD_TIMEOUT


def _target_seconds(shard_timeout, budget):
    """The size a shard is cut for: the smaller of what the window can hold and what the loop will spend.

    Measured 2026-12-16: `--window 95 --budget 50` cut the browser plan for 70s shards while the window could
    spend 50s, so the first shard had 55s of window in front of it and "did not fit", splitting into 4 parts -
    the plan paid for twice, 17 such lines in one loop and 31 windows for 35 shards. The budget is the number
    the loop actually stops at, so a shard larger than it can never be run whole.
    """
    return max(20, min(shard_timeout - 10, budget - 10))


def _shards(state, seconds=SHARD_SECONDS):
    """Files grouped so each group's measured cost lands under `seconds`. Greedy, biggest first.

    `seconds` is the window actually on offer, not a constant: a plan built for 100 s shards run in a 73 s
    window produces shards that time out and split every time, which is the cost this is here to avoid."""
    files = sorted(_files(), key=lambda f: -_cost(state, f))
    groups, load = [], []
    for f in files:
        cost = _cost(state, f)
        if not groups or (load and load[-1] + cost > seconds and len(groups) < len(files)):
            groups.append([f]); load.append(cost)
        else:
            groups[-1].append(f); load[-1] += cost
    return groups, load


def _collected(state, path):
    """How many tests this file has, from pytest's own collection, cached by the file's own bytes.

    A green is a claim about a number of tests. Without the number, a shard that ran four of its twelve
    tests and exited 0 is indistinguishable from a shard that ran twelve - and that is the one shape of
    false green this runner can produce on its own."""
    rec = (state.get("collected") or {}).get(path)
    h = _hash(path)
    if rec and rec.get("hash") == h and isinstance(rec.get("n"), int):
        return rec["n"]
    ids = _nodes(path)
    if not ids:
        return None
    state.setdefault("collected", {})[path] = {"hash": h, "n": len(ids)}
    _save(state)
    return len(ids)


def _drift_rows(state, store):
    """(planned, actual) for every shard this tree has run, where both numbers exist."""
    rows = []
    for rec in ((state.get("shards") or {}).get(store) or {}).values():
        if not isinstance(rec, dict):
            continue
        planned, actual = rec.get("planned"), rec.get("seconds")
        if planned is None or actual is None:
            continue
        rows.append((float(planned), float(actual)))
    return rows


def _drift_line(state, store):
    """Planned against actual shard time, so a stale cost cannot hide behind a green.

    The costs in the store are for deciding where a test runs, never for claiming anything is fast. If the key
    has drifted - a test got heavier without its bytes changing, a machine got slower - the only place that shows
    is here: planned against actual, with the worst shard named.
    """
    rows = _drift_rows(state, store)
    if not rows:
        return "shard time: no shard has both a planned cost and an actual one yet"
    planned = sum(p for p, _ in rows)
    actual = sum(a for _, a in rows)
    over = [r for r in rows if r[1] > r[0] * 1.2]
    worst = max(rows, key=lambda r: (r[1] - r[0]) / max(r[0], 1.0))
    return (f"shard time: planned {planned:.0f}s against actual {actual:.0f}s over {len(rows)} shard(s); "
            f"{len(over)} ran more than 20% over, worst {worst[0]:.0f}s planned against {worst[1]:.0f}s actual")


def _expected(state, group):
    """How many tests this group is supposed to run, or None when collection could not say."""
    if any("::" in item for item in group):
        return len(group)
    total = 0
    for f in group:
        n = _collected(state, f)
        if n is None:
            return None
        total += n
    return total


def _ran(rec):
    return int(rec.get("passed") or 0) + int(rec.get("failed") or 0) + int(rec.get("skipped") or 0)


def _count_ok(state, group, rec):
    """A recorded result counts only when it ran exactly the number of tests the group was supposed to have."""
    want = rec.get("expected")
    if want is None:
        want = _expected(state, group)
    return want is not None and _ran(rec) == want


def _shard_timeout(window, spent=0.0):
    """A shard may not outlive the window it runs in: a shard timeout longer than the window means the window
    kills the run mid-shard and that shard's work is thrown away.

    `spent` is what the window has already used before the shard starts - preflight, mostly. Without it the
    reserve covers preflight only up to 15s, and the runner's own tests now take about 20s: measured
    2026-12-12 at 08:02-08:06, three browser windows in a row built a 21-shard plan and died NOT RUN with no
    shard line at all, because a 93s shard could not finish inside the 88s the window had left. The same rule
    as the measurement limit, one layer down."""
    return int(max(20, min(SHARD_TIMEOUT, window - 15 - spent)))


def shard_need(state, group):
    """What this shard is expected to take, in seconds, or None when nothing measured it.

    A file that never returned inside the cap has no expected cost: the only way to learn is to attempt it,
    and that attempt is what splits it. A part of a file has no measurement of its own - its file's number
    says nothing about which tests the part holds - so a part is unmeasured too, not free."""
    total = 0.0
    for item in group:
        if "::" in item:
            return None
        rec = (state.get("durations") or {}).get(item) or {}
        if rec.get("placeholder") or not rec.get("seconds"):
            return None
        total += float(rec["seconds"])
    return total


def window_gives_shard(left, need, shard_timeout, cleanup=WINDOW_CLEANUP):
    """Whether the window can hold this shard, and the allowance it would get. Returns (start, allowance, why).

    The clock alone is not the question. Measured 2026-12-12 20:15 (log /tmp/mb16.log): window 108, budget
    100 - shard 2 went green at 70.4s, then shard 3 STARTED at elapsed 90s with 18s of window left against an
    88s allowance. The window died at its own timeout, shard 3's work was thrown away, and the next window
    could only say "killed by signal 15, which is the window's timeout - NOT RUN". A step may not outlive its
    window: the measurement limit, the killed run's pipe and the shard timeout all follow that rule already.

    So the allowance is what is really on offer - what is left, less the cleanup after it - never the cap.
    A shard whose measured cost does not fit that allowance is deferred to a fresh window instead of being
    started and killed. It is not recorded: no result is written for it, so the run ends "NOT a full pass"
    with a non-zero code, and the next window runs it from the top of its own clock."""
    allowance = min(float(shard_timeout), float(left) - float(cleanup))
    if allowance < MIN_SHARD:
        return False, allowance, (f"{left:.0f}s of window left, less the {cleanup}s cleanup, is not a shard "
                                  f"(under {MIN_SHARD}s)")
    if need is None:
        return True, allowance, f"nothing measured it; the window gives it {allowance:.0f}s"
    if float(need) > allowance:
        return False, allowance, (f"it needs {float(need):.1f}s and the {left:.0f}s left of this window can "
                                  f"give it {allowance:.1f}s")
    return True, allowance, f"it needs {float(need):.1f}s and the window gives it {allowance:.1f}s"


def _key(group):
    """A shard's identity is its file set, not its position.

    Grouping is rebuilt from measured durations, so shard 3 one night is a different set of files the next.
    Keying results by index would then let an old green answer for a different group count towards a full
    pass - a green claim that is not true. The key is the file list.
    """
    return hashlib.sha1("|".join(sorted(group)).encode()).hexdigest()[:10]


PER_TEST = re.compile(r"^([0-9.]+)s\s+\w+\s+(\S+?::\S+)$")


def _per_file(out):
    """Seconds per file, summed from pytest's own durations: the real cost, not a group average.

    `--durations=0` prints one line per test with its phase and its id; the id starts with the file. Summing
    by file is what makes the next plan describe the tree instead of a mean that fits nothing in it.
    """
    per = {}
    for line in (out or "").splitlines():
        m = PER_TEST.match(line.strip())
        if m:
            path = m.group(2).split("::")[0].replace("\\", "/")
            per[path] = per.get(path, 0.0) + float(m.group(1))
    return per


def _nodes(path):
    """The test ids inside one file, so a file too slow for one window can still be run in parts.

    Splitting a test file to fit the harness would be the instrument dictating the shape of the suite, and the
    next harness would have a different window and want a different split. pytest can run any subset of ids,
    so the harness adapts instead: the file stays one file, and the parts are how it gets run.
    """
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", path, "--collect-only", "-q", "-p", "no:randomly"],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return []
    return [ln.strip() for ln in (r.stdout or "").splitlines() if "::" in ln and ln.strip()]


def _run(group, timeout):
    started = time.time()
    fd, boots_file = tempfile.mkstemp(prefix="gexo-boots-")
    os.close(fd)
    env = dict(os.environ, GEXO_BOOT_COUNT=boots_file)
    # A run is killed as a SESSION, not as a process. Measured 2026-12-11: a measurement window died three
    # times in a row at its own timeout with no result and no line, because `subprocess.run(timeout=...)`
    # kills the pytest process and then waits for the output pipe to close - and an app server the tests
    # started inherits that pipe, so the kill never returns. The window was gone before the runner could
    # record anything, which is also why orphaned app servers turned up after gates: nothing had reaped the
    # session the killed run left behind.
    proc = subprocess.Popen([sys.executable, "-m", "pytest", *group, "-q", "-p", "no:randomly", "--tb=line",
                             "--durations=0"],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                            start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_session(proc)
        # do not wait on the output pipe: a test that started the app server may have detached it from the
        # session, so the pipe stays open and `communicate` would block until the window is gone. The result
        # of a run that was killed is None either way - what it printed does not become a measurement.
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return None
    boots = None
    try:
        with open(boots_file, encoding="utf-8") as fh:
            boots = int(fh.read().strip() or 0)
    except (OSError, ValueError):
        boots = None
    finally:
        try:
            os.unlink(boots_file)
        except OSError:
            pass
    took = time.time() - started
    tail = [ln for ln in (out or "").strip().splitlines() if ln.strip()][-1:] or [""]

    def count(word, line):
        m = re.search(r"(\d+) " + word, line)
        return int(m.group(1)) if m else 0

    # pytest writes the failing count FIRST ("3 failed, 272 passed"), so a pattern that expects
    # "N passed" to lead reads a failing run as a passing one with zero failures. Each count is read on its
    # own, in either order, and a non-zero exit with no counts at all is still a failure.
    passed = count("passed", tail[0])
    failed = count("failed", tail[0]) + count("error", tail[0]) + count("errors", tail[0])
    skipped = count("skipped", tail[0])
    if not passed and not failed and proc.returncode:
        failed = 1
    return {"passed": passed, "failed": failed, "skipped": skipped, "seconds": round(took, 1),
            "returncode": proc.returncode, "last": tail[0][:200], "per_file": _per_file(out or ""),
            "files": list(group), "boots": boots,
            "failure": _failure_detail(out or "")}


def _kill_session(proc):
    """Kill the run and everything it started.

    The tests start app servers; a killed pytest leaves them holding the output pipe, so a plain kill makes
    the wait for output never return. The whole session goes, and the box is left as clean as the run found it.
    """
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def _failure_detail(out):
    """What actually failed, in the words of the test, so a red shard does not cost a second hunt.

    A shard that fails used to print "4 passed, 1 failed" and nothing else. The failing test's own assertion
    message was in the captured output and thrown away, so finding out which assertion it was meant running
    the file again and again until it failed on its own - which for an intermittent failure is exactly the
    wrong way to learn it. This keeps the test id, the assertion line and the message.
    """
    lines = (out or "").splitlines()
    name = None
    for ln in lines:
        if ln.startswith("FAILED ") and "::" in ln:
            name = ln[len("FAILED "):].split(" ")[0]
            break
    detail = [ln.strip()[len("E "):] if ln.strip().startswith("E ") else ln.strip()
              for ln in lines if ln.strip().startswith("E ")]
    message = " | ".join(detail[:4])[:600]
    if not name and not message:
        return None
    return {"test": name, "message": message}


def _reds_path(state_file=None):
    """Where the red record lives: beside the state file, so one tree's record is not another's."""
    return os.path.join(os.path.dirname(state_file or STATE), "reds.jsonl")


def _reds_append(rec):
    path = _reds_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")


def _reds_for(tree, test=None):
    """Every red and every resolution ever recorded for a tree, oldest first.

    Append-only by construction: this reads, it never rewrites, and nothing else opens the file for writing
    except the append above. A later green is a new line, not a replacement of an older one.
    """
    out = []
    try:
        with open(_reds_path(), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("tree") != tree:
                    continue
                if test and rec.get("test") != test:
                    continue
                out.append(rec)
    except OSError:
        return []
    return out


def _record_reds(tree, label, rec):
    """What a recorded shard result means for the red record: a red ADDS its evidence, a green ADDS a
    resolution. Neither ever rewrites a line, which is the whole point - the shard record itself is keyed by
    the group and a later run replaces it, and on 2026-12-10 that is how a red's assertion text was lost.
    """
    detail = rec.get("failure") or {}
    row = {"ts": _now(), "tree": tree, "label": label, "passed": rec.get("passed"),
           "failed": rec.get("failed"), "last": rec.get("last") or ""}
    if rec.get("returncode") != 0:
        row.update({"kind": "red", "test": detail.get("test") or "", "message": detail.get("message") or ""})
    else:
        row["kind"] = "green"
    _reds_append(row)


def _reds_line(label, rec):
    """Which half of a shard's failures are registered and which are new.

    A shard that fails prints "1 passed, 1 failed" and that is the whole story it tells: a new red appearing
    in the same shard on a later run prints the identical sentence, so the only reader who could tell them
    apart is one who remembers. The line names both halves.
    """
    tid = (rec.get("failure") or {}).get("test")
    failed = rec.get("failed") or 1
    registered = 1 if tid and tid in {e.get("test") for e in _known_reds() if e.get("test")} else 0
    line = (f"{label}: {failed} failed: {registered} registered"
            + (f" ({tid})" if registered else "") + f", {failed - registered} new")
    if not tid:
        line += " (a red with no test id)"
    elif failed > 1:
        line += f"; only the first failing id is recorded, so {failed} failures cannot be split further"
    return line


def _flatten(state, group, head):
    """Every recorded result that counts towards this group: its own, or its parts' if it was split.

    `head` is the commit the results were filed under. It is not `state["head"]`, which is the tree key:
    reading the totals from the key found no shards at all and closed a fully green suite as
    "0 passed ... in 0s". The shards and their sum have to be read from the same place.
    """
    rec = state["shards"].get(head or "", {})
    kids = _split_kids(state.get("split", {}).get(_key(group)))
    if kids:
        out = []
        for kid in kids:
            out += _flatten(state, kid, head)
        return out
    r = rec.get(_key(group))
    return [r] if r else []


class SplitRecord:
    """A split: the parts, and the ids this group was given when they were cut.

    It refuses to be iterated, and that is the point. A dict does not refuse: `for part in record` yields "kids"
    and "ids", and one of those keys handed to the runner as a group became the file "i" - measured 2026-12-10,
    three windows after the shape changed, reported as "collection could not say how many tests i holds". A test
    pins the consumer that exists today; refusing iteration removes the mistake from the language of the code.
    Same rule as the tree key: a wrong thing that can be written will be written.
    """

    __slots__ = ("parts", "population")

    def __init__(self, parts, population):
        self.parts = [list(p) for p in parts]
        self.population = {f: list(ids) for f, ids in (population or {}).items()}

    def __iter__(self):
        raise TypeError("a split record is not a list of parts: read .parts, and .population for what they "
                        "were cut from")

    def __len__(self):
        raise TypeError("a split record is not a list of parts: read .parts")

    def as_json(self):
        return {"kids": self.parts, "ids": self.population}

    @classmethod
    def from_json(cls, raw):
        """Read a record off disk, in either shape: a dict with its population, or a bare list from before."""
        if isinstance(raw, cls):
            return raw
        if isinstance(raw, dict) and "kids" in raw:
            return cls(raw["kids"], raw.get("ids") or {})
        if isinstance(raw, list):
            return cls(raw, {})
        raise TypeError(f"not a split record: {raw!r}")


def _json_default(obj):
    if isinstance(obj, SplitRecord):
        return obj.as_json()
    raise TypeError(f"not JSON: {obj!r}")


def _split_kids(known):
    """The parts of a split record, old shape or new, or an empty list when there is no record."""
    if known is None:
        return []
    return SplitRecord.from_json(known).parts


def _group_population(state, group):
    """The test ids this group owns, per file.

    A whole-file entry owns every id the file collects; a `file::id` entry owns that one id. A group can own
    part of a file, and on 2026-12-10 two browser groups did exactly that: test_switch_offer.py's six ids were
    cut three and three across two group keys.
    """
    out = {}
    for entry in group:
        if "::" in entry:
            f, tid = entry.split("::", 1)
            out.setdefault(f, []).append(f + "::" + tid)      # full ids throughout, so a set compare means one thing
        else:
            out[entry] = list(_nodes(entry))
    return out


def _split_covers(state, group, known):
    """Whether the recorded parts ran every id the split was cut from.

    Judged against the ids recorded ON the split, never re-derived from the file at read time. Two questions
    were being answered by one check: whether a split ran everything it was cut from (local, closed by the
    record) and whether the file got run at all (global, the union across groups - the record layer's job).
    Re-deriving asked the local check the global question, so a correct half read as stale forever and its
    shard re-ran the whole file every window: measured 2026-12-10, 80s of a 95s window, two windows in a row,
    while a third split of the same file covered it and was never asked again.

    A record from before the population was stored falls back to the old whole-file test, so an old state file
    is not trusted on the strength of a field it does not have.
    """
    kids = _split_kids(known)
    ids = SplitRecord.from_json(known).population or None
    if ids is None:
        if len(group) != 1 or "::" in group[0]:
            return True
        have = [x for kid in kids for x in kid if "::" in x]
        n = _collected(state, group[0])
        if n is None or len(have) != n or len(set(have)) != len(have):
            return False
        got = _nodes(group[0])
        return set(have) == set(got) if got else True
    for f, want in ids.items():
        if any(x == f for kid in kids for x in kid):
            continue        # a part that is the whole file covers it
        have = [x for kid in kids for x in kid if "::" in x and x.split("::", 1)[0] == f]
        if sorted(have) != sorted(want) or len(set(have)) != len(have):
            return False
    return True


def _split_stale(state, group, known):
    """Whether this group's ids for the file have changed since the split was filed.

    The verdict keeps its meaning and changes its scope. Stale is not "the file grew" - it is "this group's
    ids for this file are not the ones the split was cut from". It invalidates rather than loops, because the
    re-cut starts from the current ids for this group, so the next window finds them covered. A record with no
    population cannot say what it was cut from, and is stale by definition.
    """
    ids = SplitRecord.from_json(known).population or None
    if ids is None:
        return True
    return _group_population(state, group) != ids


def _whole_measurement(state, group):
    """The file's own trusted measurement in seconds, or None when there is not one.

    Only a record measured against the file's current bytes counts, and only when it is a measurement: a
    placeholder, or a share of a group, is a number about something else. Reading one of those as the whole
    is how a file gets planned against a cost it never had."""
    if len(group) != 1 or "::" in group[0]:
        return None
    rec = (state.get("durations") or {}).get(group[0]) or {}
    if rec.get("hash") != _hash(group[0]):
        return None
    if rec.get("placeholder") or rec.get("unmeasurable"):
        return None
    seconds = rec.get("seconds")
    return float(seconds) if seconds is not None else None


def _parts_total(state, kids):
    """What a split's parts actually cost, summed, and how many of them recorded no number at all."""
    total, missing = 0.0, 0
    for kid in kids:
        sub = _split_kids(state.get("split", {}).get(_key(kid)))
        if sub:
            more, lost = _parts_total(state, sub)
            total += more
            missing += lost
            continue
        sec = (state.get("part_seconds") or {}).get(_key(kid))
        if sec is None:
            missing += 1
            continue
        total += float(sec)
    return round(total, 1), missing


BOOT_TEST = os.path.join("tests", "browser", "test_boot_only.py")


def _boot_seconds(state):
    """The measured cost of one browser boot, or None when this record has no measurement of one.

    A fit needs room for the boot the file will pay on top of its own work. That number is not a constant
    somebody liked the look of: it is measured, by timing the one test whose whole job is to boot the app,
    and stored in the record beside every other cost. With no measurement on record there is no margin, and
    a file without a margin is not treated as fitting - guessing the margin is how the boundary case got
    missed in the first place."""
    rec = (state.get("durations") or {}).get(BOOT_TEST) or {}
    if rec.get("hash") != _hash(BOOT_TEST):
        return None
    if rec.get("placeholder") or rec.get("unmeasurable"):
        return None
    seconds = rec.get("seconds")
    return float(seconds) if seconds else None


FIT_MARGIN = 0.97        # a run has to land inside 97% of the window to count as fitting


def _fits_window(whole, window, boot):
    """Whether a file's whole run fits the timeout the shard will actually enforce, with a margin.

    The measurement is what the file costs; the boot is what it costs again when it runs whole in a shard.
    A measurement equal to the timeout is not a fit: 85.0s against an 85s timeout was judged fitting, ran,
    and timed out, which cost a window to learn what this comparison already knew.

    The margin is the same lesson one step out. Measured 2026-12-11: test_switch_offer.py came out at 94.3s
    against a 95s window on one run and 95.0s on the next, so the same tree split the file on one run and
    ran it whole on the other - the decision sat inside the measurement's own variance. 97% of the window
    moves the decision out of that noise while still accepting a fit that was measured succeeding: 78.7s
    whole + 3.4s boot against an 85s window (96.6%) ran whole and passed, and it stays a fit here; 94.3s
    against 95s (99.3%) does not. The price is that a file right at the edge is split anyway, a few seconds
    of boot, which is cheaper than a partition that changes under a green. The partition must not depend on
    which run measured it."""
    if whole is None or boot is None:
        return False
    return float(whole) + float(boot) <= float(window) * FIT_MARGIN


def _fit_line(name, whole, window, boot):
    """Why a file was or was not treated as fitting, with the number that governed."""
    base = os.path.basename(name)
    if boot is None:
        return (f"fit: {base} measures {whole:.1f}s against a {window:.0f}s timeout and there is no measured "
                f"boot on record, so it is not treated as fitting - the margin cannot be invented")
    verdict = "fits" if _fits_window(whole, window, boot) else "does not fit"
    return (f"fit: {base} {verdict}: {whole:.1f}s measured + {boot:.1f}s measured boot against a "
            f"{window:.0f}s timeout")


def _split_verdict(whole, parts, window, whole_failed=False, boot=None):
    """What a file that had to be split is actually asking for: three states, not two.

    A file that fits the window should be run whole - a split there buys nothing and pays a boot per part.
    A file that does not fit has to be split, because there is nowhere else to put it, and a split whose
    parts add up to less than the whole is earning its keep. A file that does not fit and whose parts cost
    more than the whole is not asking for a better split at all: it is asking for less work per file, which
    is fewer boots. That is a structural fix, and flagging it with the number that proves it turns it from a
    mystery into a line in the report."""
    out = {"whole": None if whole is None else round(float(whole), 1),
           "parts": round(float(parts), 1), "window": float(window),
           "fits": None, "delta": None, "needs_structure": False, "verdict": "unknown-whole"}
    if whole is None:
        return out
    out["fits"] = _fits_window(whole, window, boot)
    out["delta"] = round(float(parts) - float(whole), 1)
    if whole_failed:
        # the measurement said it would fit and a whole run at this version of the file timed out anyway.
        # The outcome outranks the arithmetic: a line that recommends "run it whole" here would be the
        # runner contradicting its own record, which is what it printed tonight.
        out["verdict"] = "whole-failed"
    elif out["fits"]:
        out["verdict"] = "fits-whole"
    elif out["delta"] > 0:
        out["verdict"] = "needs-structure"
        out["needs_structure"] = True
    else:
        out["verdict"] = "split-earns-it"
    return out


def _split_line(v):
    """One line per split: the whole's number, the parts' number, and what the difference means."""
    name = os.path.basename(v.get("file") or "?")
    if v.get("whole") is None:
        return (f"split: {name} parts {v['parts']:.1f}s against a {v['window']:.0f}s window, whole not "
                f"measured - no verdict on whether the split earns its boots")
    if v.get("verdict") == "whole-failed":
        return (f"split: {name} whole {v['whole']:.1f}s measured inside the {v['window']:.0f}s window but a "
                f"whole run at this version timed out, so the split stands; parts {v['parts']:.1f}s "
                f"({v['delta']:+.1f}s)")
    if v["verdict"] == "fits-whole":
        return (f"split: {name} whole {v['whole']:.1f}s fits the {v['window']:.0f}s window, parts "
                f"{v['parts']:.1f}s ({v['delta']:+.1f}s) - run it whole")
    if v["needs_structure"]:
        return (f"split: {name} whole {v['whole']:.1f}s does not fit the {v['window']:.0f}s window, parts "
                f"{v['parts']:.1f}s ({v['delta']:+.1f}s) - the split costs more than it saves, so this "
                f"file needs fewer boots, not a better split")
    return (f"split: {name} whole {v['whole']:.1f}s does not fit the {v['window']:.0f}s window, parts "
            f"{v['parts']:.1f}s ({v['delta']:+.1f}s) - the split earns its boots")


def _dropped_split_line(label, name, why, window):
    """A decision, in words that cannot be read as a failure: its own author took this for a timeout."""
    return (f"{label}: decision - dropped the split for {os.path.basename(name)} because it {why}; "
            f"the file runs whole in this window")


def _stale_split_line(label, name):
    """The other decision: the recorded parts no longer name every test the file holds."""
    return (f"{label}: decision - dropped the split recorded for {os.path.basename(name)} because it no "
            f"longer names every test the file holds; the file runs whole in this window and is split "
            f"afresh if it does not fit")


def _timeout_split_line(label, window, parts):
    """A run that did not fit: this is the line that reports the window being lost."""
    return f"{label}: did not fit {window}s, split into {parts} parts"


def _settle_split(state, group, kids, window):
    """Record the split's own total next to the whole's, once its parts have run.

    Written where the parts finish rather than at planning time, because the numbers it compares only exist
    after the parts have run. A split with a part that recorded no number gets no verdict: a total with a
    hole in it is not a total."""
    whole = _whole_measurement(state, group)
    parts, missing = _parts_total(state, kids)
    if not parts or missing:
        return None
    failed = (state.get("whole_failed") or {}).get(group[0]) == _hash(group[0])
    v = _split_verdict(whole, parts, window, whole_failed=failed, boot=_boot_seconds(state))
    v["file"] = group[0]
    v["parts_count"] = len(kids)
    state.setdefault("split_verdict", {})[_key(group)] = v
    _save(state)
    print(_split_line(v))
    return v


def _split_lines(state):
    """Every split verdict this state holds, the ones needing a structural fix first."""
    rows = list((state.get("split_verdict") or {}).values())
    if not rows:
        return "split: none - no file needed splitting"
    rows.sort(key=lambda v: (not v.get("needs_structure"), -(v.get("delta") or 0)))
    return "\n".join(_split_line(v) for v in rows)


def _group_green(state, head, group):
    """A group is green when its own run passed and ran the tests it was supposed to, or when every part it
    was split into did. A run that exits 0 having run fewer tests than the group holds is not green: the
    count is the only thing standing between a cut-short shard and a false green.

    A shard whose only failure is a registered known red counts as DONE, not as green: it ran, its result is
    recorded, and the verdict at the end names the red. Without this the gate could never close on a tree
    carrying a known red - `ran` counted green shards only, so the known-reds branch, which needs every shard
    in, was unreachable for the exact case it was written for. Measured on the browser gate at c01d5e7:
    shard 4 recorded the snackbar red, `ran` stayed at 3 of 18, and the run printed "NOT a full pass" on
    every window while re-running nothing it could use.
    """
    rec = state["shards"].get(head, {})
    own = rec.get(_key(group)) or {}
    if (own.get("returncode") == 0 or _known_red_ok(own)) and _count_ok(state, group, own):
        return True
    known = state.get("split", {}).get(_key(group))
    kids = _split_kids(known)
    return bool(kids) and _split_covers(state, group, known) and all(_group_green(state, head, kid) for kid in kids)


def shard_plan(state, head, group, shard_timeout, out_of_time=False):
    """What the loop should do with one group: skip it, run it whole, run its parts, or re-cut its parts.

    This is the decision that decides what runs, and it used to live inside main() where no test could reach
    it. That is not a style complaint: the loop's copy of the shard-green rule drifted from _group_green and
    re-ran a shard the summary counted as green, twice, at 79.9 s a window (fb2e2cb, log /tmp/b186.log). A
    rule defined inside main() can only be proven by a log; a rule defined here can be proven by a test.

    "done" covers a shard whose only failure is a registered known red: it ran, its result is recorded, and
    the verdict at the end names the red - see _group_green.
    """
    if _group_green(state, head, group):
        return "done"
    if out_of_time:
        return "out-of-time"
    known = state.get("split", {}).get(_key(group))
    if known is not None and _split_covers(state, group, known) and not _split_stale(state, group, known):
        whole = _whole_measurement(state, group)
        tried = (state.get("whole_failed") or {}).get(group[0]) == _hash(group[0])
        if whole is not None and _fits_window(whole, shard_timeout, _boot_seconds(state)) and not tried:
            # the window on offer can hold the whole file now - a bigger budget, or a smaller file - so a
            # boot per part buys nothing. One attempt per version of the file: if the whole run times out
            # anyway, the measurement was optimistic and the split stands.
            return "drop-split"
        return "kids"
    if known is not None:
        # the file grew since the parts were cut: run the file again and let it be split afresh
        return "stale-split"
    return "whole"


KNOWN_REDS = os.path.join(ROOT, "tests", "known_reds.json")


def _suite_entries(entries, browser):
    """The registrations that belong to the suite being run.

    The one list covers both suites, so a check that an entry no longer fails has to look only at the entries
    this pass could have failed: the units gate would otherwise call every browser registration stale, and the
    browser gate would call every unit one stale, and both would fail for a list that is correct.
    """
    prefix = os.path.join("tests", "browser") + os.sep
    if browser:
        return [e for e in entries if str(e.get("test") or "").startswith(prefix)]
    return [e for e in entries if not str(e.get("test") or "").startswith(prefix)]


def stale_registrations(entries, failing):
    """Registrations this pass did NOT see fail.

    A red that is fixed and stays on the list is a licence to break it again without anyone noticing, which is
    the opposite of what the list is for: the gate has to fail until the entry is removed, so the diff shows
    the list shrinking when a defect is cured.
    """
    failing = set(t for t in failing if t)
    return [e.get("test") for e in entries if e.get("test") and e["test"] not in failing]


def _known_reds():
    """The reds the gate is allowed to carry, each with its cause, its date and what it stands for."""
    try:
        with open(KNOWN_REDS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _known_red_ok(rec):
    """Whether this recorded shard failed only on a registered known red, so the shard is done and its red is
    the verdict's business rather than a reason to run it again."""
    test = (rec.get("failure") or {}).get("test")
    if not test:
        return False
    return test in {e.get("test") for e in _known_reds() if e.get("test")}


def _failing_tests(state, store, groups):
    """The test ids this pass saw fail, in the form the known-red verdict needs them.

    A split group has no record of its own - only its parts do - so this has to read the same records the
    totals read. Reading the top-level key alone counted a part's failure in the total while leaving it out of
    the attribution, and the verdict then said "a red with no test id" while the id and its assertion sat in
    the part's record: measured 2026-12-10 on the browser gate, 1 failed of 129 across 21 shards, the red being
    the registered snackbar test in shard 4 part 1.
    """
    out = []
    for g in groups:
        for rec in _flatten(state, g, store):
            t = (rec.get("failure") or {}).get("test")
            if t and t not in out:
                out.append(t)
    return out


def _registration_live(entry, today):
    """Whether a registration still allows its red.

    It has to carry the date it stops being allowed. An entry with no date, or an unreadable one, is not live:
    a red allowed forever is a red that was quietly reclassified as acceptable.
    """
    raw = entry.get("expires")
    if not raw:
        return False
    try:
        return date.fromisoformat(str(raw)) >= today
    except ValueError:
        return False


def registration_age_line(entries, today=None):
    """How old the oldest registration is, and how long the nearest one has left.

    The gate printed the registered date and left the arithmetic to whoever reads the log: measured
    2026-12-16, the line read "(2026-12-10, 1 assertion(s))", which is the same on the day it was registered
    and forty days later. An expiry only forces a re-look on the day it arrives, so the age is what says
    whether a registration is being watched or has been sitting there.
    """
    today = today or date.today()
    dated = []
    for e in entries:
        try:
            dated.append((date.fromisoformat(str(e.get("registered"))), e))
        except (TypeError, ValueError):
            continue
    if not dated:
        return ""
    oldest_day, oldest = min(dated, key=lambda d: d[0])
    parts = [f"oldest registration {max(0, (today - oldest_day).days)} day(s) old "
             f"({oldest_day.isoformat()})"]
    expiring = []
    for e in entries:
        try:
            expiring.append((date.fromisoformat(str(e.get("expires"))), e))
        except (TypeError, ValueError):
            continue
    if expiring:
        when, e = min(expiring, key=lambda d: d[0])
        left = (when - today).days
        parts.append(f"next expiry in {left} day(s) ({when.isoformat()})" if left >= 0
                     else f"an entry expired {-left} day(s) ago ({when.isoformat()})")
    return ", ".join(parts)


def known_reds_verdict(failing, entries, baseline=None, today=None):
    """Can this red pass the gate, or does it stop it?

    A red on the list does not block; a red off it does. So does a list that has grown since the baseline was
    recorded - a list that only ever gets longer is a gate that slowly stops gating. And so does a run that
    cannot name its failing tests: "somebody is failing, we cannot say who" is not a listed red, it is an
    unattributable one. So does a registered red whose registration has expired or never carried an expiry
    date, because a red that is allowed forever is not registered, it is accepted.

    failing: the test ids this pass saw fail. entries: the list. baseline: the entry count first recorded.
    today: the day the gate is running, so an expiry can be tested without waiting for it.
    """
    today = today or date.today()
    listed = {e.get("test"): e for e in entries if e.get("test")}
    failing = [t for t in failing if t]
    off = [t for t in failing if t not in listed]
    if failing and not off and baseline is not None and len(entries) > baseline:
        return "grew", []
    if failing and not off and len(entries) and len(failing):
        stale = [t for t in failing if not _registration_live(listed[t], today)]
        if stale:
            return "expired", stale
        if all(listed[t].get("cause") for t in failing):
            return "listed", [t for t in failing]
    return "off-list", off or failing or ["a red with no test id"]


def _combined(state, head, groups):
    done = []
    for g in groups:
        done += _flatten(state, g, head)
    done = [d for d in done if d]
    total = {"passed": sum(s["passed"] for s in done), "failed": sum(s["failed"] for s in done),
             "skipped": sum(s["skipped"] for s in done), "seconds": round(sum(s["seconds"] for s in done), 1)}
    return total, sum(1 for g in groups if _group_green(state, head, g))


def main(argv):
    global STATE, GLOB
    global UNKNOWN
    browser = "--browser" in argv
    if browser:
        # the browser suite is the same problem: 21 minutes of Chrome boots, longer than any window, and a
        # number that has to be tied to a commit to mean anything
        GLOB = os.path.join("browser", "test_*.py")
        # a browser file boots Chrome for every test in it, so an unmeasured one is 40 seconds, not 15. Sized
        # low, the first plan packs six files into a shard, the shard times out, and the whole attempt is
        # thrown away - the expensive way to learn what one file costs.
        UNKNOWN = 40
    # --remeasure names files, so its arguments must not be mistaken for the command
    remeasure = []
    if "--remeasure" in argv:
        i = argv.index("--remeasure")
        for a in argv[i + 1:]:
            if a.startswith("--"):
                break
            remeasure.append(a)
        argv = [a for j, a in enumerate(argv) if j != i and a not in remeasure]
    cmd = [a for a in argv[1:] if not a.startswith("--") and not a.replace(".", "").isdigit()]
    cmd = cmd[0] if cmd else "status"
    budget = 100.0
    if "--budget" in argv:
        budget = float(argv[argv.index("--budget") + 1])
    window = WINDOW
    if "--window" in argv:
        window = float(argv[argv.index("--window") + 1])
    # How long one file may take to measure. A file that does not return inside it is recorded unmeasurable
    # WITH the limit it was given, and a caller can raise the limit for one dedicated window instead of
    # guessing: the record then reads "did not return in 300s", which is a measurement, not a skip.
    measure_limit = MEASURE_TIMEOUT
    if "--measure-limit" in argv:
        measure_limit = float(argv[argv.index("--measure-limit") + 1])
    # A measurement-only window: it measures and stops, and it never plans or runs a shard. Named for what it
    # is for so every log line says which kind of window it was, and so a shard run cannot borrow it: the
    # shard timeout is computed from the window and never from this, and this path returns before any shard
    # is planned. It exists because a 95s browser file cannot be measured in a window that also holds a 20s
    # preflight and a 20s reserve for the shards that follow - five files had stopped being measurable at all.
    measure_only = "--measure-only" in argv
    measure_reserve = 8 if measure_only else 20      # no shard phase follows, so less is held back
    # what this window can offer a measurement at most: the number an unmeasurable verdict is judged against
    globals()["MEASURE_CEILING"] = float(min(MEASURE_TIMEOUT, max(0.0, window - measure_reserve)))
    shard_timeout = _shard_timeout(window)
    target_seconds = _target_seconds(shard_timeout, budget)   # cut for the window AND the budget it spends
    global STATE
    key = _tree_key()
    STATE = _state_path(key, browser)
    state = _load()
    if remeasure:
        # A file measured in the leftovers of a window was never given a fair try, and the record says
        # "unmeasurable" as if it had been. Naming it clears that record so it is measured again - alone, at
        # the head of the queue, with the whole window in front of it. This is the alternative to a blanket
        # "killed N times" rule: one named file, one window of its own, and the verdict only after that.
        durations = state.setdefault("durations", {})
        for rel in remeasure:
            if durations.pop(rel, None) is not None:
                print(f"measure: {os.path.basename(rel)} cleared - it is measured again in a window of its own")
            else:
                print(f"measure: {os.path.basename(rel)} has no record to clear - measuring it anyway")
        _save(state)
    head = _head()
    # a window that started and never reported is a state of the gate, not something the next reader has to
    # remember: say it before anything else, on every invocation, so `status` carries it beside the shards
    window_started = time.time()
    stale = _window_line(state, key)
    if stale:
        print(stale)
    if cmd == "run":
        if not _window_begin(state, "browser" if "--browser" in argv else "units", key):
            return 2
        atexit.register(_window_end)
    # the partition is frozen for a commit: re-sharding after every measured shard would move files between
    # groups, and a green answer for a set of files that no longer exists is not a green answer for this tree
    if state.get("groups_head") != key or not state.get("groups"):
        groups, load = _shards(state, target_seconds)
        state["groups"], state["groups_head"] = groups, key
        state["groups_target"] = target_seconds
        # Was this partition cut from measurements, or from guesses? Measured costs only exist after a
        # measurement window, so a partition built while any file is still unmeasured is a guess and may be
        # rebuilt once - and only once - when the real numbers are in. The flag is what says which, so the
        # rebuild below cannot fire on every later window just because nothing is left to measure.
        unmeasured = [f for f in _files()
                      if not (state.get("durations", {}).get(f) or {}).get("hash") == _hash(f)]
        state["partition_from_guesses"] = bool(unmeasured)
        _save(state)
    else:
        groups = state["groups"]
        load = [sum(_cost(state, f) for f in g) for g in groups]

    if cmd == "reset":
        _save({"durations": {}, "shards": {}, "head": None})
        print("units: every recorded shard result forgotten")
        return 0

    if cmd == "plan":
        for i, (g, cost) in enumerate(zip(groups, load), 1):
            detail = " ".join(f"{os.path.basename(f)}={_cost(state, f):.0f}s" for f in g)
            print(f"shard {i}: ~{cost:.0f}s  {detail}")
        print(_heavy_line(state))
        return 0

    if cmd == "key":
        # What the key is made of, path by path. The key was described as "the tree's contents" for a day and
        # that phrase is why a shard store keyed to the commit hash could sit under a doc that claimed the
        # tree: the phrase sounds true and enumerates nothing. This prints the inputs, so the definition is
        # the list rather than the prose, and a mismatch between the two shows up as a diff.
        for path, digest in _key_inputs():
            print(f"  in  {path}  {digest}")
        for path in _key_skipped():
            print(f"  out {path}  (ignored)")
        print(f"key: {key}")
        return 0

    if cmd == "run":
        # before anything is measured: a red runner is a lost hour, not a red shard
        preflight_began = time.time()
        cached = (state.get("preflight") or {})
        if cached.get("key") == key:
            # the runner's own tests are part of the tree, so a green for this tree key is a green for these
            # files: re-running them costs 20s of every window, which is most of a browser file
            ok = True
            detail = (f"preflight: already checked on tree {key} at {cached.get('at')} - not re-run "
                      f"(the tree key covers the runner tests it ran)")
            spent = preflight_began - window_started      # this window spent nothing on it
        else:
            ok, detail = runner_preflight()
            spent = time.time() - window_started
            if ok:
                state["preflight"] = {"key": key, "at": _now(),
                                      "seconds": round(time.time() - preflight_began, 1)}
                _save(state)
        # the shards are sized for the window that is really left, not the one the call asked for
        shard_timeout = _shard_timeout(window, spent)
        target_seconds = _target_seconds(shard_timeout, budget)
        if ok and detail:
            print("units: " + detail)
        if not ok:
            print("units: the runner's own tests are red, so nothing was measured and nothing was run - "
                  "a defect in the thing that produces the number is not a shard result")
            for line in detail.splitlines():
                print("units:   " + line)
            return 1

    if cmd == "run" and "--allow-dirty" not in argv:
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout
        dirty = [ln for ln in dirty.splitlines() if ln.strip() and ".units-state" not in ln
                 and ".browser-state" not in ln]
        if dirty:
            print("units: the tree has uncommitted changes, so a green here would be a green for no commit: "
                  + "; ".join(dirty[:4]))
            return 4

    if state.get("head") != key:
        # a split is a property of the file ("this one does not fit a window"), not of the commit, so it is
        # kept across heads: otherwise every new head pays the same 95 s timeout again just to learn what the
        # last head already knew
        state = {"durations": state.get("durations", {}), "shards": {}, "head": key,
                 "split": state.get("split", {}), "part_seconds": state.get("part_seconds", {})}
    # Shard results are filed under the TREE, not the commit: a docs-only commit leaves the tree
    # identical, and filing by commit made it throw away every measured browser shard - 105 seconds and
    # a Chrome boot per file - while docs/VERIFICATION.md has claimed since 2026-12-07 that greens are
    # keyed to the tree. Measured: b135b44 -> dca9878 (docs only) kept tree-109694baab1b and the gate
    # started shard 1/18 again. `head` stays for display; `store` is what results are filed under.
    store = state["head"]
    done = state["shards"].setdefault(store, {})

    if cmd == "run":
        # the clock starts when the WINDOW started, not when the measuring started. Preflight runs before this
        # and spends about 20s of the window; a limit computed from a clock that began after it lands the
        # run's own kill at the window's edge, and the window goes first - which is the 2026-12-11 wedge
        # again, one layer down. Measured live at 23:43: window 100, preflight ~20s, first limit printed
        # "80s of the 80s left", and the window was killed at 110s with the last file still running.
        started = window_started

        # Measure before planning, one file at a time.
        #
        # A shard that overruns its window is killed and its work is thrown away, so a plan built from guesses
        # pays for the same file twice and learns nothing. One file at a time cannot be too big to measure
        # (a single file that will not fit is named and skipped), and what it measures is what the plan uses.
        todo = [f for f in _files() if _needs_measure(state, f)]
        todo.sort(key=lambda f: (f not in remeasure, f))     # the named files first, so they get the window
        if todo:
            shared = {}
            for f in todo:
                for rel, is_shared in _changed_parts(state, f):
                    if is_shared:
                        shared.setdefault(rel, []).append(f)
            for rel, files in sorted(shared.items()):
                print(f"measure: re-measuring {len(files)} file(s) because {rel} changed - that file is "
                      f"shared, so no test owns its cost", flush=True)
            for f in todo:
                if time.time() - started > budget:
                    break
                # The limit is what is actually LEFT in this window, not a constant.
                #
                # Measured 2026-12-11: three windows in a row (b654-b656) passed preflight, started a
                # measurement and died at their own timeout with no "measure:" line and no record. The limit
                # was a fixed 95s while preflight had already spent ~19s of a 112s window, so the run's own
                # kill landed after the window's and the window went first - and a window that dies cannot
                # record anything, so the next window retried the same file. It is the rule shards already
                # follow (see _shard_timeout): a step allowed to outlive its window takes the window with it.
                left = window - measure_reserve - (time.time() - started)
                if left < 15:
                    print(f"measure: {os.path.basename(f)} not started - {left:.0f}s left in this window, "
                          f"too little to measure anything honestly", flush=True)
                    break
                limit = min(measure_limit, left)
                met = ((state.get("durations") or {}).get(f) or {}).get("measured_limit")
                if met is not None and float(met) + 5 >= limit and \
                        ((state.get("durations") or {}).get(f) or {}).get("unmeasurable"):
                    print(f"measure: {os.path.basename(f)} skipped - already measured unmeasurable at "
                          f"{float(met):.0f}s and this window can give {limit:.0f}s", flush=True)
                    continue
                # named before the run, so a window that dies has said what it was on
                print(f"measure: {os.path.basename(f)} starting (limit {limit:.0f}s of the {left:.0f}s left)",
                      flush=True)
                result = _run([f], limit)
                if result is None:
                    # heavier than one window: record it as at least that heavy, so the planner gives it a
                    # shard of its own and the shard splits by test id when it runs
                    # the record has to answer "what happened here" a month later, not just "unmeasurable":
                    # a real attempt ran, at this limit, on this tree, at this time. And if the file is run
                    # in split parts, the number the planner uses is the SUM of those parts - a bound, not a
                    # measurement - and the record says which of the two it is standing on.
                    split_parts = sum(len(p) for rec in (state.get("split") or {}).values()
                                      for p in getattr(rec, "parts", [])) if state.get("split") else 0
                    state.setdefault("durations", {})[f] = _unmeasurable_record(
                        f, limit, split_parts=split_parts, tree=key)
                    # and in the store beside the measurements, so the next tree does not pay for it again
                    _store_remember(f, state["durations"][f])
                    _save(state)
                    print(f"measure: {os.path.basename(f)} did not return in {limit:.0f}s - recorded "
                          f"unmeasurable with that limit, and the planner gives it a shard of its own")
                    continue
                state.setdefault("durations", {})[f] = {"seconds": round(max(1.0, result["seconds"]), 1),
                                                        "hash": _hash(f),
                                                        "key_parts": [list(kp) for kp in _key_parts(f)]}
                # and into the store, which is what makes the next tree skip this file: the measurement
                # path is the one that measures, so it is the one that has to remember
                _store_write(f, result["seconds"], _hash(f))
                if result.get("boots"):
                    # what the boots in this measurement cost, so a later boot change can be estimated in
                    # shadow: the arithmetic is only meaningful with both numbers stored beside the result
                    state["durations"][f]["boots"] = result["boots"]
                    state["durations"][f]["boot"] = _boot_seconds(state)
                _save(state)
                print(f"measure: {os.path.basename(f)} {result['seconds']}s, {result['passed']} passed, "
                      f"{result['failed']} failed")
            left = [f for f in _files()
                    if not (state.get("durations", {}).get(f) or {}).get("hash") == _hash(f)]
            if left:
                print(f"units: {len(left)} file(s) still to measure before any shard can be sized")
                return 2
            if measure_only:
                # measured, and nothing else: a measurement window reports measurements and no shard verdict
                print("units: measurement-only window - measured, no shard was planned or run here")
                return 0
            # The partition was cut from guesses; with real numbers it is rebuilt ONCE. The flag, not "no
            # file is left to measure", is what decides: that condition is true on every later window too, so
            # reading it rebuilt the partition every window, moved files between groups, and changed their
            # keys - which silently threw away the green shards recorded under the old keys. Measured
            # 2026-12-11 on tree-3cd5e19a3928: the plan line moved 241.9 -> 230.7 -> 232.3s and the progress
            # went 3 of 4 shards green back to 1 of 4, window after window.
            if state.get("partition_from_guesses"):
                state["groups"], state["groups_head"] = None, None
                groups, load = _shards(state, target_seconds)
                state["groups"], state["groups_head"] = groups, key
                state["groups_target"] = target_seconds
                state["partition_from_guesses"] = False
                _save(state)
                print(f"plan: partition rebuilt once from real measurements - {len(groups)} shard(s)")

        def ensure(group, label):
            """Run a group; if it does not fit the per-shard timeout, split it in half and run the halves.

            A group that cannot finish inside one window is not a group: it gets smaller, and the parts are
            what count. That is the difference between a suite with an end you can see and one that keeps
            being relaunched from the top.
            """
            plan = shard_plan(state, store, group, shard_timeout, time.time() - started > budget)
            if plan == "done":
                return True
            if plan == "out-of-time":
                return False
            # What the window can still give THIS shard, not the cap. The cap is what a window with nothing
            # spent in it can hold; by the time the third shard runs, the window has less, and a shard given
            # the cap runs past the window's own kill - taking the summary and the verdict with it.
            # Measured 2026-12-12 22:01 (/tmp/u1004.log): the last shard overran its measurement by 19s, the
            # next was correctly deferred, and the accounting then ran past the 112s kill: the run lost its
            # verdict line and the window was recorded as killed. A step may not outlive its window, and the
            # shard's timeout is the step.
            grant = min(float(shard_timeout),
                        window - measure_reserve - (time.time() - started) - WINDOW_CLEANUP)
            if grant < MIN_SHARD:
                print(f"units: {label} deferred to a fresh window - {grant:.0f}s left in this window is not "
                      f"a shard (under {MIN_SHARD}s) - NOT RUN, not a pass")
                return False
            grant = int(grant)
            if plan == "drop-split":
                whole = _whole_measurement(state, group)
                boot = _boot_seconds(state)
                state["split"].pop(_key(group), None)
                _save(state)
                print(_fit_line(group[0], whole, shard_timeout, boot))
                print(_dropped_split_line(label, group[0],
                                          f"measures {whole:.1f}s and fits the {shard_timeout}s window",
                                          shard_timeout))
            elif plan == "kids":
                # the parts, not the record: iterating the record yields its keys, and a key run as a group is
                # how a window spent itself collecting the file "i"
                known = _split_kids(state["split"][_key(group)])
                ok = all(ensure(kid, label + "." + str(i)) for i, kid in enumerate(known, 1))
                if ok:
                    _settle_split(state, group, _split_kids(known), shard_timeout)
                return ok
            elif plan == "stale-split":
                state["split"].pop(_key(group), None)
                _save(state)
                print(_stale_split_line(label, group[0]))
            result = _run(group, grant)
            if result is None:
                kids = None
                if len(group) > 1:
                    mid = len(group) // 2
                    kids = [group[:mid], group[mid:]]
                elif len(group) == 1 and "::" not in group[0]:
                    # a whole run of this file has now failed at this version of it: that is the evidence
                    # that the measurement was optimistic, and it is why the split stands next time
                    state.setdefault("whole_failed", {})[group[0]] = _hash(group[0])
                    _save(state)
                    ids = _nodes(group[0])
                    if len(ids) > 1:
                        # a file that is already known to be heavier than a window goes straight to quarters:
                        # halves of a 209 s file are still over the window, and each attempt costs the whole
                        # timeout to learn that
                        k = 4 if len(ids) >= 8 else 2
                        size = -(-len(ids) // k)
                        kids = [ids[i:i + size] for i in range(0, len(ids), size)]
                if kids:
                    # the population goes on the record: coverage is judged against what this group owned when
                    # the parts were cut, and staleness against what it owns now
                    state.setdefault("split", {})[_key(group)] = SplitRecord(
                        kids, _group_population(state, group))
                    _save(state)
                    print(_timeout_split_line(label, grant, len(kids)))
                    return all(ensure(kid, label + "." + str(i)) for i, kid in enumerate(kids, 1))
                print(f"{label}: {group[0]} did not fit {grant}s and has nothing to split - run it by hand")
                return False
            want = _expected(state, group)
            result["expected"] = want
            # What the plan believed this shard would cost, kept beside what it did cost. The costs are for
            # balancing shards, and a cost that has quietly drifted is a lie that looks like a slow machine:
            # with both numbers on the record, the gap shows up in the gate line instead of as a gate that
            # suddenly takes twenty minutes.
            result["planned"] = round(sum(_cost(state, f) for f in group), 1)
            done[_key(group)] = result
            # A window is killed by the caller's timeout, not by this program: without this save the result
            # lives only in memory until the end of the run, so a window that runs out of budget records
            # nothing and the next window starts the same shard again. Measured: five browser windows, all
            # green, and .browser-state.json still held zero shard results.
            _save(state)
            if want is None:
                print(f"{label}: collection could not say how many tests {group[0]} holds - "
                      f"{result['passed']} ran, count unverified, NOT green")
                return False
            if _ran(result) != want:
                print(f"{label}: ran {_ran(result)} of {want} tests ({result['passed']} passed, "
                      f"{result['failed']} failed) - a count gap is not a pass")
                _save(state)
                return False
            _record_reds(key, label, result)
            per = result.get("per_file") or {}
            if any("::" in f for f in group):
                state.setdefault("part_seconds", {})[_key(group)] = result["seconds"]
                _save(state)
                print(f"{label}: {result['passed']} passed, {result['failed']} failed, {result['seconds']}s  "
                      f"part of {group[0].split('::')[0]}")
                if result["returncode"] != 0:
                    if result.get("failure"):
                        print(f"{label}: what failed - {result['failure']['test']}: "
                              f"{result['failure']['message']}")
                    print(_reds_line(label, result))
                return result["returncode"] == 0
            for f in group:
                # the file's own measured seconds when pytest reported them, and only if it did not, its
                # share of the group - with the hash it was measured at, so a later edit invalidates it
                got = per.get(f)
                share = got is None
                if share:
                    got = result["seconds"] / max(1, len(group))
                state["durations"][f] = {"seconds": round(max(1.0, got), 1), "hash": _hash(f),
                                         "key_parts": [list(kp) for kp in _key_parts(f)]}
                if not share:
                    _store_write(f, max(1.0, got), _hash(f))
                if share:
                    # a share of a group is not a measurement of this file: flagged, so it is measured on its
                    # own next time instead of standing in for the file's cost
                    state["durations"][f]["placeholder"] = True
            _save(state)
            print(f"{label}: {result['passed']} passed, {result['failed']} failed, {result['seconds']}s  "
                  f"{' '.join(os.path.basename(f) for f in group)}")
            if result["returncode"] != 0:
                if result.get("failure"):
                    print(f"{label}: what failed - {result['failure']['test']}: "
                          f"{result['failure']['message']}")
                print(_reds_line(label, result))
            return result["returncode"] == 0

        for i, group in enumerate(groups, 1):
            # the clock is not the only question: a shard started with less window left than it needs is a
            # shard whose work is thrown away, and a window that dies records nothing at all
            left = window - measure_reserve - (time.time() - started)
            # A shard that is already done is skipped, never deferred: its measured cost can sit above what
            # is left in a window and deferring it would hold the whole gate behind work that is finished.
            # Measured 2026-12-12 22:07: shard 4 was green and needed 89.8s, and the loop deferred it on
            # every window from the top, 4 of 8 green, doing nothing - the gate could never close.
            if not _group_green(state, store, group):
                start, allowance, why = window_gives_shard(left, shard_need(state, group), shard_timeout)
                if not start:
                    # A shard that cannot fit even a window with nothing spent in it is not a candidate for a
                    # fresh window: it is too big to run whole, and the run's own timeout is what splits it.
                    fresh = window_gives_shard(window - measure_reserve, shard_need(state, group), shard_timeout)
                    if fresh[0]:
                        print(f"units: shard {i}/{len(groups)} deferred to a fresh window - {why} - "
                              f"NOT RUN, not a pass")
                        break
                    print(f"units: shard {i}/{len(groups)} is bigger than any window - {why} - running it "
                          f"anyway, so its own timeout is what splits it")
            if not ensure(group, f"shard {i}/{len(groups)}"):
                print(f"units: budget spent, shard {i} of {len(groups)} still to run")
                break

    print(_plan_line(state, groups))
    total, ran = _combined(state, store, groups)

    # Accounting, not arithmetic: every file in the suite has to be inside a shard that recorded a result.
    # The failure this catches is a parse that misreads pytest's summary - "3 failed, 272 passed" was once
    # recorded as 0 failed - and the only visible symptom was a total that came up short. A gate that does
    # not add up is a broken gate, so it says so out loud instead of printing a green.
    covered = set()
    def files_of(group):
        out = set()
        for item in group:
            out.add(item.split("::")[0])
        kids = _split_kids(state.get("split", {}).get(_key(group)))
        if kids and _group_green(state, head, group):
            for kid in kids:
                out |= files_of(kid)
        return out

    for g in groups:
        if _group_green(state, store, g):
            covered |= files_of(g)
    missing = sorted(set(_files()) - covered)
    if ran == len(groups) and missing:
        print(f"units: {len(missing)} file(s) are in the suite but inside no recorded shard: "
              f"{' '.join(os.path.basename(f) for f in missing)} - NOT a full pass")
        return 3
    want_all = 0
    unknown = []
    for g in groups:
        n = _expected(state, g)
        if n is None:
            unknown.append(g[0].split("::")[0])
        else:
            want_all += n
    got_all = total["passed"] + total["failed"] + total["skipped"]
    if ran == len(groups) and total["failed"] == 0 and (unknown or got_all != want_all):
        print(f"units: every shard ran but the count does not add up - {got_all} tests ran, "
              f"{want_all} expected"
              + (f", collection failed for {' '.join(sorted(set(unknown)))}" if unknown else "")
              + " - NOT a full pass")
        return 3
    if ran == len(groups) and total["failed"] == 0:
        stale = stale_registrations(_suite_entries(_known_reds(), browser), [])
        if stale:
            print(f"units: {total['passed']} passed, 0 failed across {ran} shards on {key} ({head}) - but "
                  f"{len(stale)} registered red(s) no longer fail, so the list is out of date and the gate "
                  f"will not call this green:")
            for t in stale:
                print(f"units:   no longer fails: {t} - remove it from tests/known_reds.json in the same "
                      f"commit that fixes it")
            return 1
        print(f"units: {total['passed']} passed, 0 failed, {total['skipped']} skipped across {ran} shards "
              f"on {key} ({head}) in {total['seconds']}s - the whole suite, every shard, same tree, "
              f"{got_all} of {want_all} tests counted; {_measure_line(state)}; {_ignoring()}")
        print(_drift_line(state, store))
        print(_heavy_line(state))
        if _estimate_lines(state):
            print(_estimate_lines(state))
        print(_split_lines(state))
        return 0
    if ran == len(groups):
        entries = _known_reds()
        if state.get("known_reds_baseline") is None and entries:
            state["known_reds_baseline"] = len(entries)
            _save(state)
        failing = _failing_tests(state, store, groups)
        verdict, named = known_reds_verdict(failing, entries, state.get("known_reds_baseline"))
        stale = stale_registrations(entries, failing) if verdict == "listed" else []
        if stale:
            print(f"units: {total['failed']} failed of {total['passed'] + total['failed']} across {ran} "
                  f"shards on {key} ({head}) - the red is registered, but {len(stale)} other registration(s) "
                  f"no longer fail, so the list is out of date:")
            for t in stale:
                print(f"units:   no longer fails: {t} - remove it from tests/known_reds.json in the same "
                      f"commit that fixes it")
            return 1
        if verdict == "listed":
            print(f"units: {total['failed']} failed of {total['passed'] + total['failed']} across {ran} shards "
                  f"on {key} ({head}) - every one of them a registered known red, not a pass:")
            for t in named:
                e = next(x for x in entries if x.get("test") == t)
                print(f"units:   known red {t} ({e.get('registered')}, {e.get('assertions')} assertion(s)): "
                      f"{e.get('cause')}")
            age = registration_age_line(entries)
            if age:
                print(f"units:   {age}")
            print(_heavy_line(state))
            print(_split_lines(state))
            return 0
        if verdict == "expired":
            print(f"units: {total['failed']} FAILED of {total['passed'] + total['failed']} across {ran} "
                  f"shards on {key} ({head}) - a registered red is past its expiry date or carries none, "
                  f"so the gate will not carry it:")
            for t in named:
                e = next((x for x in entries if x.get("test") == t), {})
                print(f"units:   expired registration {t} (registered {e.get('registered')}, "
                      f"expires {e.get('expires') or 'no date given'}) - re-register it with a date and a "
                      f"reason, or fix it")
            return 1
        if verdict == "grew":
            print(f"units: the known-reds list has grown to {len(entries)} entries from "
                  f"{state.get('known_reds_baseline')} - a list that only gets longer stops being a gate")
            return 1
        print(f"units: {total['failed']} FAILED of {total['passed'] + total['failed']} across {ran} shards on {key} ({head})")
        for t in named:
            print(f"units:   not a known red: {t}")
        return 1
    print(f"units: {ran} of {len(groups)} shards green on {key} ({head}), "
          f"{total['passed']} passed so far - NOT a full pass; {_measure_line(state)}; {_ignoring()}")
    print(_heavy_line(state))
    print(_split_lines(state))
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
