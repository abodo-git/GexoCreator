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
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, ".units-state.json")
SHARD_SECONDS = 80          # what one shard is aimed at, comfortably inside a 120 s call
UNKNOWN = 15                # a file with no measured cost yet
SUMMARY = re.compile(r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) (?:skipped|error[s]?))?")


def _files():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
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


def _run(group):
    started = time.time()
    r = subprocess.run([sys.executable, "-m", "pytest", *group, "-q", "-p", "no:randomly", "--tb=line"],
                       cwd=ROOT, capture_output=True, text=True)
    took = time.time() - started
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-1:] or [""]
    m = SUMMARY.search(tail[0])
    passed = int(m.group(1)) if m else 0
    failed = int(m.group(2) or 0) if m else (1 if r.returncode else 0)
    skipped = int(m.group(3) or 0) if m else 0
    return {"passed": passed, "failed": failed, "skipped": skipped, "seconds": round(took, 1),
            "returncode": r.returncode, "last": tail[0][:200]}


def _combined(state, head):
    done = [s for s in state["shards"].get(head, {}).values() if s]
    total = {"passed": sum(s["passed"] for s in done), "failed": sum(s["failed"] for s in done),
             "skipped": sum(s["skipped"] for s in done), "seconds": round(sum(s["seconds"] for s in done), 1)}
    return total, len(done)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    budget = 100.0
    if "--budget" in argv:
        budget = float(argv[argv.index("--budget") + 1])
    state = _load()
    groups, load = _shards(state)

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
        for i, group in enumerate(groups, 1):
            if done.get(str(i), {}).get("failed") == 0 and done.get(str(i)):
                continue
            if time.time() - started > budget:
                print(f"units: budget spent, shard {i} of {len(groups)} still to run")
                break
            result = _run(group)
            done[str(i)] = result
            for f in group:
                state["durations"][f] = max(1.0, result["seconds"] / max(1, len(group)))
            _save(state)
            print(f"shard {i}/{len(groups)}: {result['passed']} passed, {result['failed']} failed, "
                  f"{result['seconds']}s  {' '.join(os.path.basename(f) for f in group)}")

    total, ran = _combined(state, head)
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
