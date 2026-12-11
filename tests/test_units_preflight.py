"""The runner's own tests run before any measurement window.

A defect in the thing that produces the number must not be discovered by the number's production. Measured
2026-12-10: a guard in the split record raised inside `_group_green` after thirty minutes of browser measurement,
and the fix moved the tree, so the same thirty minutes ran again - the third re-measure of the day. The runner's
own files cost about nine seconds; if one is red, nothing else runs.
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

RED_RUNNER_TEST = """\
def test_the_runner_itself_is_wrong():
    assert 1 == 2, "the runner's own test is red"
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


def _run(root, *args):
    return subprocess.run([sys.executable, os.path.join(root, "tools", "units.py"), *args],
                          cwd=root, capture_output=True, text=True, timeout=180)


def test_a_red_runner_test_stops_the_run_before_anything_is_measured(tmp_path):
    root = _fixture(tmp_path, {"test_units_self.py": RED_RUNNER_TEST, "test_app.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode != 0, out
    assert "the runner's own tests are red" in out, out
    assert "the runner's own test is red" in out, out
    assert "measure:" not in out, "the run measured something after its own tests were red:\n" + out


def test_a_green_runner_test_lets_the_run_measure(tmp_path):
    root = _fixture(tmp_path, {"test_units_self.py": "def test_ok():\n    assert True\n", "test_app.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "measure:" in out, out


def test_a_tree_with_no_runner_tests_says_the_preflight_was_skipped(tmp_path):
    """Not-checked must not read like checked-and-green."""
    root = _fixture(tmp_path, {"test_app.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "preflight: no runner tests on this tree, skipped" in out, out
    assert "measure:" in out, out


def test_a_green_preflight_says_it_ran_and_passed(tmp_path):
    """Checked-and-green and not-checked must not read the same in a log.

    The skip line for a tree with no runner tests is distinct and correct; the green case printed nothing, so
    a log could not tell "the runner's own tests ran and passed" from "nothing ran". Measured 2026-12-11: a
    green run's log carried no preflight line at all.
    """
    root = _fixture(tmp_path, {"test_units_self.py": "def test_ok():\n    assert True\n", "test_app.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "preflight: the runner's own tests ran and passed" in out, out


def test_the_plan_prints_its_own_sum(tmp_path):
    """The shard count is a number a reader has to trust; the loads and their sum are what produce it.

    Measured 2026-12-11: a run's log carried the shard count and nothing that could be checked against it -
    the arithmetic lived only in the state file and in docs/VERIFICATION.md.
    """
    root = _fixture(tmp_path, {"test_app.py": GREEN})
    done = _run(root, "run", "--allow-dirty")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "plan: 1 shard(s) from 1 entr(ies)" in out, out
    assert "loads sum" in out and "measured at" in out, out


def test_the_partition_is_not_rebuilt_on_a_second_window(tmp_path):
    """A partition cut from measurements is frozen for the tree, not rebuilt every window.

    Measured 2026-12-11 on tree-3cd5e19a3928: the rebuild fired on every window after measurement closed,
    because its condition was "no file is left to measure" - true forever once it is true once. Each rebuild
    re-packed the files from refined costs, which changed the groups' keys and silently dropped the green
    shards recorded under the old ones: the plan line moved 241.9 -> 230.7 -> 232.3s and the progress went
    from 3 of 4 shards green back to 1 of 4.
    """
    root = _fixture(tmp_path, {"test_a.py": GREEN, "test_b.py": GREEN, "test_c.py": GREEN})
    first = _run(root, "run", "--allow-dirty")
    out = first.stdout + first.stderr
    assert first.returncode == 0, out
    assert "partition rebuilt once from real measurements" in out, out
    second = _run(root, "run", "--allow-dirty")
    out2 = second.stdout + second.stderr
    assert second.returncode == 0, out2
    assert "partition rebuilt" not in out2, (
        "the partition was rebuilt again on a window with nothing left to measure, which re-keys the groups "
        "and drops the shards already green:\n" + out2)


def test_a_measurement_near_the_window_is_treated_as_over_it():
    """The decision must not sit inside the measurement's own variance.

    Measured 2026-12-11: test_switch_offer.py came out at 94.3s against a 95s window on one run and 95.0s
    on the next, so the same tree split the file on one run and ran it whole on the other. A threshold read
    off a single sample puts the decision inside the noise; a margin moves it out, and the price - a file
    that might have fitted is split anyway - is a few seconds of boot, far cheaper than a partition that
    changes under a green.
    """
    from tools.units import _fits_window
    assert _fits_window(94.3, 95.0, 0.0) is False, "94.3s against a 95s window was called a fit"
    assert _fits_window(92.2, 95.0, 0.0) is False, "97% of the window was called a fit"
    assert _fits_window(80.0, 95.0, 0.0) is True, "80s against a 95s window is comfortably inside it"
