"""A window that never reported is a state of the gate, not a silence.

The browser gate is eighteen windows of about a window each, and a window that dies takes its shard with it.
Read off the shard list alone, a killed window is indistinguishable from a shard nobody has got to yet, which
is how two killed measurement windows read as a failure at 15:26 and had to be explained by hand. Three states:
green, red, not-run.

Both ways a window dies are covered, because they need different code: a polite SIGTERM, which a handler can
record, and a process that is simply gone, where no handler of ours runs at all and the reader has to decide.
"""
import json
import os
import re
import signal
import shutil
import subprocess
import sys
import textwrap
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(os.path.dirname(HERE), "tools", "units.py")

SLOW = """\
import time

def test_slow_enough_to_be_killed():
    time.sleep(30)
"""


def _fixture(tmp_path, files):
    root = tmp_path / "tree"
    (root / "tools").mkdir(parents=True)
    (root / "tests").mkdir()
    shutil.copy(RUNNER, root / "tools" / "units.py")
    for name, body in files.items():
        (root / "tests" / name).write_text(textwrap.dedent(body))
    who = ["-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture"]
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", *who, "commit", "-qm", "fixture"]):
        done = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        assert done.returncode == 0, f"{' '.join(cmd)}: {done.stdout}{done.stderr}"
    return root


def _state_file(root):
    """The state file for the tree the runner is on: the tree key is the file's name, so it is found by tree."""
    d = root / ".units-state"
    return next(iter(sorted(d.glob("*.json"))), None) if d.is_dir() else None


def _run(root, *args):
    return subprocess.run([sys.executable, os.path.join(root, "tools", "units.py"), *args],
                          cwd=root, capture_output=True, text=True, timeout=180)


def test_a_window_killed_by_its_timeout_is_not_run(tmp_path):
    root = _fixture(tmp_path, {"test_slow.py": SLOW})
    proc = subprocess.Popen([sys.executable, os.path.join(root, "tools", "units.py"), "run", "--allow-dirty"],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        # wait until the window has actually opened, so this is a killed window and not a killed start-up
        deadline = time.time() + 60
        state = {}
        while time.time() < deadline:
            try:
                path = _state_file(root)
                state = json.loads(path.read_text() or "{}") if path else {}
            except (OSError, ValueError):
                state = {}          # the runner has not written its first state file yet
            if state.get("window"):
                break
            time.sleep(0.2)
        assert state.get("window"), "the runner never recorded that a window had started"
        proc.send_signal(signal.SIGTERM)
        out = proc.communicate(timeout=60)[0]
    finally:
        if proc.poll() is None:
            proc.kill()
    assert "NOT RUN" in out, out
    assert "killed by signal" in out, out

    # and the next reader sees it, from the shard report, without being told
    after = _run(root, "status")
    assert "NOT RUN" in after.stdout, after.stdout
    assert "killed by signal" in after.stdout, after.stdout


def test_a_window_whose_process_is_gone_is_not_run(tmp_path):
    """No handler runs on SIGKILL, so the reader must not trust the writer to have been polite."""
    root = _fixture(tmp_path, {"test_slow.py": SLOW})
    out = _run(root, "status").stdout
    tree = re.search(r"(tree-[0-9a-f]{12})", out).group(1)
    state_path = root / ".units-state" / (tree + ".json")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    state["window"] = {"kind": "browser", "tree": "tree-deadbeef", "started_at": "2026-12-10T15:26:07",
                       "pid": gone.pid}
    state_path.write_text(json.dumps(state))
    after = _run(root, "status")
    assert "NOT RUN" in after.stdout, after.stdout
    assert "is gone" in after.stdout, after.stdout
    assert "2026-12-10T15:26:07" in after.stdout, after.stdout
    assert "tree-deadbeef" in after.stdout, after.stdout


def test_a_window_that_reported_leaves_no_record(tmp_path):
    root = _fixture(tmp_path, {"test_one.py": "def test_one_and_one():\n    assert 1 + 1 == 2\n"})
    done = _run(root, "run", "--allow-dirty")
    assert done.returncode == 0, done.stdout + done.stderr
    path = _state_file(root)
    state = json.loads(path.read_text())
    assert "window" not in state, state.get("window")
    after = _run(root, "status")
    assert "NOT RUN" not in after.stdout, after.stdout
