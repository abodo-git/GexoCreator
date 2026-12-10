"""The runner, started as a real process on a tiny fixture tree.

Every other test of this runner calls its functions. The failures that cost real time were wiring: an import
missing at module scope, and a red shard that printed counts and threw the failing assertion away. Neither is
visible to a test that never starts the process, so this copies the runner into a throwaway tree with one test
file in it, runs it the way the gate runs it, and reads what comes back.
"""
import os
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

RED = """\
def test_one_and_one_is_three():
    assert 1 + 1 == 3, "one and one are two"
"""


def _fixture(tmp_path, files):
    """A tree the runner can own: the runner itself, one test file, and a git repository so a result has a
    commit to belong to."""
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


def _run(root, *args):
    return subprocess.run([sys.executable, os.path.join(root, "tools", "units.py"), *args],
                          cwd=root, capture_output=True, text=True, timeout=180)


def test_a_tiny_green_suite_closes_through_a_real_process(tmp_path):
    root = _fixture(tmp_path, {"test_one.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "1 passed, 0 failed" in out, out


def test_a_tiny_red_suite_says_which_assertion_failed(tmp_path):
    root = _fixture(tmp_path, {"test_one.py": RED})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    # any non-zero is a red: 1 when the shard ran and failed inside the budget, 2 when the budget was spent
    # before the run could close. Both mean "not green", and pinning one of them would be pinning the clock.
    assert done.returncode != 0, out
    assert "NOT a full pass" in out, out
    assert "test_one_and_one_is_three" in out, out
    assert "one and one are two" in out, out


def test_shard_results_are_filed_under_the_tree_not_the_commit(tmp_path):
    """A docs-only commit must not invalidate a measured shard.

    The store was keyed to the commit hash. A docs-only commit leaves the tree byte-identical, so every
    measured browser shard was thrown away and re-bought - 105 s and a Chrome boot per file. Measured on the
    real gate: b135b44 to dca9878 (docs/VERIFICATION.md only, tree unchanged) restarted shard 1/18, while
    docs/VERIFICATION.md has claimed since 2026-12-07 that greens are keyed to the tree.

    This asserts on the store rather than on a "measure:" line, because the measure phase re-measures a
    placeholder cost every pass by design and would hide the difference. The sentinel makes the question
    unambiguous: a shard record that survives a docs-only commit was not invalidated; one that disappears
    was.
    """
    import json

    root = _fixture(tmp_path, {"test_one.py": GREEN})
    first = _run(root, "run", "--allow-dirty")
    assert first.returncode == 0, first.stdout + first.stderr
    tree = [w for w in first.stdout.split() if w.startswith("tree-")]
    assert tree, first.stdout
    tree_key = tree[0].split(")")[0]

    state_path = next(iter((root / ".units-state").glob("*.json")), None)
    assert state_path, "the run wrote no state file for its tree"
    state = json.loads(state_path.read_text())
    # the defect: results were filed under the commit, so a docs-only commit could never match them
    assert list(state["shards"]) == [tree_key], f"shard results are filed under {list(state['shards'])}, not {tree_key}"
    assert state["shards"][tree_key], "the green run recorded no shard result at all"

    # a marker the runner will not rewrite, so its survival means the record was kept rather than refiled
    state["shards"][tree_key]["tests/test_sentinel.py"] = {"sentinel": True}
    state_path.write_text(json.dumps(state))

    # a docs-only commit: docs/ is in IGNORED, so the key must not move. Only the docs file is staged:
    # `git add -A` here also swept in tests/__pycache__/*.pyc, which is not ignored, and that moved the key -
    # which is how this test first failed for the wrong reason.
    (root / "docs").mkdir()
    (root / "docs" / "VERIFICATION.md").write_text("notes, no code\n")
    who = ["-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture"]
    for cmd in (["git", "add", "docs/VERIFICATION.md"], ["git", *who, "commit", "-qm", "docs only"]):
        done = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        assert done.returncode == 0, f"{' '.join(cmd)}: {done.stdout}{done.stderr}"

    second = _run(root, "run", "--allow-dirty")
    assert second.returncode == 0, second.stdout + second.stderr
    after = json.loads(state_path.read_text())
    assert after["head"] == tree_key, f"the tree key moved on a docs-only commit: {after['head']} != {tree_key}"
    assert after["shards"].get(tree_key, {}).get("tests/test_sentinel.py") == {"sentinel": True}, (
        "a docs-only commit invalidated a measured shard result:\n" + second.stdout)
