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

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, ".units-state.json")
GLOB = "test_*.py"          # which suite: the unit files by default, the browser files with --browser
SHARD_SECONDS = 100         # what one shard is aimed at, comfortably inside a 120 s call
SHARD_TIMEOUT = 112         # a group that needs longer than this is split, not retried
                            # 112 leaves the call's remaining seconds for the summary line, and a
                            # browser shard with freshly added cases lands near 100
UNKNOWN = 15                # a file with no measured cost yet
SUMMARY = re.compile(r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) (?:skipped|error[s]?))?")


def _files():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", GLOB))):
        out.append(os.path.relpath(path, ROOT))
    return out


def _head():
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"durations": {}, "shards": {}, "head": None}


def _save(state):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)


def _shards(state):
    """Files grouped so each group's measured cost lands under SHARD_SECONDS. Greedy, biggest first."""
    dur = state.get("durations", {})
    files = sorted(_files(), key=lambda f: -dur.get(f, UNKNOWN))
    groups, load = [], []
    for f in files:
        cost = dur.get(f, UNKNOWN)
        if not groups or (load and load[-1] + cost > SHARD_SECONDS and len(groups) < len(files)):
            groups.append([f]); load.append(cost)
        else:
            groups[-1].append(f); load[-1] += cost
    return groups, load


def _key(group):
    """A shard's identity is its file set, not its position.

    Grouping is rebuilt from measured durations, so shard 3 one night is a different set of files the next.
    Keying results by index would then let an old green answer for a different group count towards a full
    pass - a green claim that is not true. The key is the file list.
    """
    return hashlib.sha1("|".join(sorted(group)).encode()).hexdigest()[:10]


def _run(group, timeout):
    started = time.time()
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *group, "-q", "-p", "no:randomly", "--tb=line"],
                           cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    took = time.time() - started
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-1:] or [""]
    m = SUMMARY.search(tail[0])
    passed = int(m.group(1)) if m else 0
    failed = int(m.group(2) or 0) if m else (1 if r.returncode else 0)
    skipped = int(m.group(3) or 0) if m else 0
    return {"passed": passed, "failed": failed, "skipped": skipped, "seconds": round(took, 1),
            "returncode": r.returncode, "last": tail[0][:200]}


def _flatten(state, group):
    """Every recorded result that counts towards this group: its own, or its parts' if it was split."""
    rec = state["shards"].get(state.get("head") or "", {})
    kids = state.get("split", {}).get(_key(group))
    if kids:
        out = []
        for kid in kids:
            out += _flatten(state, kid)
        return out
    r = rec.get(_key(group))
    return [r] if r else []


def _group_green(state, head, group):
    """A group is green when its own run passed, or when every part it was split into passed."""
    rec = state["shards"].get(head, {})
    if rec.get(_key(group), {}).get("returncode") == 0:
        return True
    kids = state.get("split", {}).get(_key(group))
    return bool(kids) and all(_group_green(state, head, kid) for kid in kids)


def _combined(state, head, groups):
    done = []
    for g in groups:
        done += _flatten(state, g)
    done = [d for d in done if d]
    total = {"passed": sum(s["passed"] for s in done), "failed": sum(s["failed"] for s in done),
             "skipped": sum(s["skipped"] for s in done), "seconds": round(sum(s["seconds"] for s in done), 1)}
    return total, sum(1 for g in groups if _group_green(state, head, g))


def main(argv):
    global STATE, GLOB
    if "--browser" in argv:
        # the browser suite is the same problem: 21 minutes of Chrome boots, longer than any window, and a
        # number that has to be tied to a commit to mean anything
        STATE = os.path.join(ROOT, ".browser-state.json")
        GLOB = os.path.join("browser", "test_*.py")
    cmd = [a for a in argv[1:] if not a.startswith("--") and not a.replace(".", "").isdigit()]
    cmd = cmd[0] if cmd else "status"
    budget = 100.0
    if "--budget" in argv:
        budget = float(argv[argv.index("--budget") + 1])
    state = _load()
    # the partition is frozen for a commit: re-sharding after every measured shard would move files between
    # groups, and a green answer for a set of files that no longer exists is not a green answer for this tree
    if state.get("groups_head") != _head() or not state.get("groups"):
        groups, load = _shards(state)
        state["groups"], state["groups_head"] = groups, _head()
        _save(state)
    else:
        groups = state["groups"]
        load = [sum(state.get("durations", {}).get(f, UNKNOWN) for f in g) for g in groups]

    if cmd == "reset":
        _save({"durations": {}, "shards": {}, "head": None})
        print("units: every recorded shard result forgotten")
        return 0

    if cmd == "plan":
        for i, (g, cost) in enumerate(zip(groups, load), 1):
            print(f"shard {i}: ~{cost:.0f}s  {' '.join(os.path.basename(f) for f in g)}")
        return 0

    head = _head()
    if state.get("head") != head:
        state = {"durations": state.get("durations", {}), "shards": {}, "head": head}
    done = state["shards"].setdefault(head, {})

    if cmd == "run":
        started = time.time()

        def green(group):
            if done.get(_key(group), {}).get("returncode") == 0:
                return True
            kids = state.get("split", {}).get(_key(group))
            return bool(kids) and all(green(kid) for kid in kids)

        def ensure(group, label):
            """Run a group; if it does not fit the per-shard timeout, split it in half and run the halves.

            A group that cannot finish inside one window is not a group: it gets smaller, and the parts are
            what count. That is the difference between a suite with an end you can see and one that keeps
            being relaunched from the top.
            """
            if green(group):
                return True
            if time.time() - started > budget:
                return False
            known = state.get("split", {}).get(_key(group))
            if known:      # already known not to fit: go straight to the parts instead of timing out again
                return all(ensure(kid, label + "." + str(i)) for i, kid in enumerate(known, 1))
            result = _run(group, SHARD_TIMEOUT)
            if result is None and len(group) > 1:
                mid = len(group) // 2
                kids = [group[:mid], group[mid:]]
                state.setdefault("split", {})[_key(group)] = kids
                _save(state)
                print(f"{label}: did not fit {SHARD_TIMEOUT}s, split into {len(kids)} parts")
                return all(ensure(kid, label + "." + str(i)) for i, kid in enumerate(kids, 1))
            if result is None:
                print(f"{label}: {group[0]} did not fit {SHARD_TIMEOUT}s on its own - run it by hand")
                return False
            done[_key(group)] = result
            for f in group:
                state["durations"][f] = max(1.0, result["seconds"] / max(1, len(group)))
            _save(state)
            print(f"{label}: {result['passed']} passed, {result['failed']} failed, {result['seconds']}s  "
                  f"{' '.join(os.path.basename(f) for f in group)}")
            return result["returncode"] == 0

        for i, group in enumerate(groups, 1):
            if not ensure(group, f"shard {i}/{len(groups)}"):
                print(f"units: budget spent, shard {i} of {len(groups)} still to run")
                break

    total, ran = _combined(state, head, groups)
    if ran == len(groups) and total["failed"] == 0:
        print(f"units: {total['passed']} passed, 0 failed, {total['skipped']} skipped across {ran} shards "
              f"on {head} in {total['seconds']}s - the whole suite, every shard, same tree")
        return 0
    if ran == len(groups):
        print(f"units: {total['failed']} FAILED of {total['passed'] + total['failed']} across {ran} shards on {head}")
        return 1
    print(f"units: {ran} of {len(groups)} shards green on {head}, "
          f"{total['passed']} passed so far - NOT a full pass")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
