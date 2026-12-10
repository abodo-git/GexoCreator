"""Prove every browser file runs in reverse order, so a shared Chrome is safe to trust.

The forward pass proves only that a file's tests pass in the order the file lists them, which is exactly the
order a hidden dependency would be satisfied in. Reverse order is the cheap half of the isolation proof, and
it is the half that catches a test leaning on the one before it: run one file's ids backwards and see.

One pytest invocation per file, appended to a log that a later run resumes from, because a full sweep is
longer than one window. The summary at the end is read from the log when it prints, never carried from when
the window started - a summary that reports the state at launch says "4 to go" on a finished sweep and sends
somebody hunting for a bug that does not exist.

    python tools/browser_reverse.py --budget 100        # one window's worth, resuming
    python tools/browser_reverse.py --budget 100 --all  # keep going regardless of the budget
"""
import argparse
import glob
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, ".browser-reverse.txt")


def _files():
    return sorted(glob.glob(os.path.join("browser", "test_*.py"), root_dir=os.path.join(ROOT, "tests"))
                  ) if sys.version_info >= (3, 10) else sorted(
        os.path.relpath(p, os.path.join(ROOT, "tests"))
        for p in glob.glob(os.path.join(ROOT, "tests", "browser", "test_*.py")))


def _proved():
    if not os.path.exists(LOG):
        return {}
    out = {}
    for line in open(LOG, encoding="utf-8"):
        if line.strip():
            parts = line.rstrip("\n").split("\t")
            out[parts[0]] = parts[1]
    return out


def _ids(rel):
    r = subprocess.run([sys.executable, "-m", "pytest", os.path.join("tests", rel), "--collect-only", "-q"],
                       cwd=ROOT, capture_output=True, text=True)
    return [ln.strip() for ln in r.stdout.splitlines() if "::" in ln]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=100.0, help="seconds of work before this window stops")
    ap.add_argument("--all", action="store_true", help="ignore the budget and sweep everything")
    args = ap.parse_args(argv)
    started, did = time.time(), 0
    for rel in _files():
        if rel in _proved():
            continue
        if not args.all and time.time() - started > args.budget:
            break
        ids = _ids(rel)
        if not ids:
            continue
        t = time.time()
        r = subprocess.run([sys.executable, "-m", "pytest"] + list(reversed(ids)) + ["-q", "-p", "no:cacheprovider"],
                           cwd=ROOT, capture_output=True, text=True)
        sec = round(time.time() - t, 1)
        tail = ([ln for ln in r.stdout.strip().splitlines() if ln.strip()] or [""])[-1][:90]
        verdict = "PASS" if r.returncode == 0 else "FAIL"
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{rel}\t{verdict}\t{sec}\t{len(ids)}\t{tail}\n")
        did += 1
        print(f"{verdict} {sec:6.1f}s {len(ids):3d} ids  {os.path.basename(rel)}  {tail[:60]}", flush=True)
    # read the log as it is now, not as it was when this window started
    proved = _proved()
    failed = sorted(f for f, v in proved.items() if v != "PASS")
    left = [f for f in _files() if f not in proved]
    print(f"reverse: {sum(1 for v in proved.values() if v == 'PASS')} of {len(_files())} file(s) pass in "
          f"reverse order, {len(failed)} fail, {len(left)} not proved yet, {did} in this window")
    for f in failed:
        print(f"reverse: {f} FAILS in reverse order - its tests are a sequence, not a set; give it its own "
              f"browser and name the dependency")
    return 1 if failed else (0 if not left else 2)


if __name__ == "__main__":
    sys.exit(main())
