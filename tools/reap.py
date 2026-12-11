"""Find the children a process left behind, so a harness can fail instead of leaking them.

A test cell that starts an app server and does not reap it leaves a process holding a port after the cell
ends. Measured 2026-12-11: an app server from a browser cell was still listening on port 42627 long after the
cell had finished, and only a manual sweep found it. A count of reaped children can pass while one survives,
so the harness asks a condition instead: every child the cell started is gone when the cell ends.
"""
import os
import subprocess
import time


def children(pid):
    """The live children of `pid`, as (pid, command) pairs, oldest first."""
    try:
        out = subprocess.run(["pgrep", "-P", str(int(pid))], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    kids = []
    for line in out.split():
        if not line.strip().isdigit():
            continue
        kids.append((int(line), _cmdline(int(line))))
    return kids


def _cmdline(pid):
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as fh:
            return fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
    except OSError:
        return ""


def _state(pid):
    """"Z" for a zombie: the process is dead and holds nothing but its entry in the table."""
    try:
        with open(f"/proc/{int(pid)}/stat", "rb") as fh:
            raw = fh.read().decode("utf-8", "replace")
        return raw.rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return ""


def alive(pids):
    """Which of these are still running, given pids or (pid, command) pairs.

    `os.kill(pid, 0)` fails once the process is gone, but it SUCCEEDS for a zombie - a dead process nobody
    has reaped yet, which holds no port and no memory. A zombie is not a child left behind, so it is not
    counted: the defect this exists for is a process still doing something after its cell ended.
    """
    out = []
    for item in pids:
        pid = int(item[0] if isinstance(item, (tuple, list)) else item)
        try:
            os.kill(pid, 0)
        except OSError:
            continue
        if _state(pid) == "Z":
            continue
        out.append((pid, _cmdline(pid)))
    return out


def assert_reaped(before, what="the harness", grace=2.0):
    """Raise on the first child left behind.

    `before` is what the cell owned while it was alive - the check has to be made against that list, because
    once the parent dies its children are reparented and no longer answer to `pgrep -P`. A killed child takes
    a moment to actually die, so the condition is polled for `grace` seconds: the defect this is for is a
    process that is still there minutes later, not one that is on its way out.
    """
    deadline = time.time() + grace
    left = alive([pid for pid, _ in before])
    while left and time.time() < deadline:
        time.sleep(0.05)
        left = alive([pid for pid, _ in before])
    if left:
        first = left[0]
        raise AssertionError(
            f"{what} left {len(left)} child process(es) behind: pid {first[0]} ({first[1][:120]})"
            + (f" and {len(left) - 1} more" if len(left) > 1 else ""))
