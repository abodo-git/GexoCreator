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
