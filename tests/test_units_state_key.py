"""A result filed for one tree must not be green for another.

The state used to be one file with a `head` field meant to hold the tree key, and the loop took the filing key
from that field. Nothing ever wrote it, so it held whatever tree the file was created on, forever. Measured on
the real gate at 16:07 on 2026-12-10: `.browser-state.json` carried head=tree-eb16f676112e, which is the commit
before, while the tree running was tree-514cda0d6033 - every browser result was filed under a tree that was not
the one running, and a green could be read for a tree nobody had measured.

The check has to move the tree without touching the tests, because a different file set is a different shard
key and would hide the defect behind a missing record instead of a stale one.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(os.path.dirname(HERE), "tools", "units.py")

GREEN = """\
def test_one_and_one():
    assert 1 + 1 == 2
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


def _commit(root, message):
    who = ["-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture"]
    for cmd in (["git", "add", "-A"], ["git", *who, "commit", "-qm", message]):
        done = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        assert done.returncode == 0, f"{' '.join(cmd)}: {done.stdout}{done.stderr}"


def _run(root, *args):
    return subprocess.run([sys.executable, os.path.join(root, "tools", "units.py"), *args],
                          cwd=root, capture_output=True, text=True, timeout=180)


def _green_count(out):
    """Green shards and total, from either line the runner closes with: a full pass counts itself green."""
    m = re.search(r"units: (\d+) of (\d+) shards green", out)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"units: \d+ passed, 0 failed, \d+ skipped across (\d+) shards", out)
    assert m, out
    return int(m.group(1)), int(m.group(1))


def test_a_result_filed_for_one_tree_is_not_green_for_another(tmp_path):
    root = _fixture(tmp_path, {"test_one.py": GREEN})
    first = _run(root, "run", "--allow-dirty")
    assert first.returncode == 0, first.stdout + first.stderr
    green, total = _green_count(first.stdout)
    assert green == total, first.stdout

    # the tree moves and the tests do not: same shard key, different tree
    with open(root / "tools" / "units.py", "a", encoding="utf-8") as f:
        f.write("\n# a change that moves the tree and nothing else\n")
    _commit(root, "a change that moves the tree")

    after = _run(root, "status")
    green, total = _green_count(after.stdout)
    assert green == 0, (
        "a shard measured on the previous tree reads as green on this one:\n" + after.stdout)


def test_the_tree_key_is_the_state_file_name(tmp_path):
    """No field may decide which tree a result belongs to: the path does."""
    root = _fixture(tmp_path, {"test_one.py": GREEN})
    first = _run(root, "run", "--allow-dirty")
    assert first.returncode == 0, first.stdout + first.stderr
    key = re.search(r"(tree-[0-9a-f]{12})", first.stdout).group(1)
    path = root / ".units-state" / (key + ".json")
    assert path.exists(), sorted(p.name for p in (root / ".units-state").glob("*"))
    state = json.loads(path.read_text())
    assert state["head"] == key, state["head"]
