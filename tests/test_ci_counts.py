"""The counts line the CI job prints, parsed against real pytest output.

These fixtures are the actual summary lines from CI run 47640328824, plus the two shapes that run did not
produce. The parser exists because a shell version of it reported "passed 303, failed 0" beside a red file, so
the shapes it must read are pinned here rather than remembered.
"""
import pytest

from tools.ci_counts import totals


def test_a_file_where_everything_passed():
    assert totals(["tests/test_cover.py: 59 passed in 49.84s\n"]) == (59, 0, 0)


def test_a_file_with_a_failure_and_a_warning():
    # the line from run 47640328824 that the old awk turned into "failed 0"
    assert totals(["tests/test_ui.py: 1 failed, 86 passed, 1 warning in 10.02s\n"]) == (86, 1, 0)


def test_several_files_are_summed():
    lines = ["tests/test_a.py: 10 passed in 8.29s\n",
             "tests/test_ui.py: 1 failed, 86 passed, 1 warning in 10.02s\n",
             "tests/test_b.py: 2 failed, 3 passed, 1 skipped in 0.42s\n"]
    assert totals(lines) == (99, 3, 1)


def test_a_file_that_reported_nothing_is_not_a_pass():
    assert totals(["tests/test_broken.py: NO RESULT LINE\n"]) == (0, 0, 0)


def test_an_error_counts_as_a_failure():
    assert totals(["tests/test_x.py: 1 error in 0.10s\n"]) == (0, 1, 0)


def test_a_warning_on_its_own_is_not_a_test():
    assert totals(["tests/test_y.py: 4 passed, 2 warnings in 1.00s\n"]) == (4, 0, 0)


@pytest.mark.parametrize("line,expected", [
    ("10 passed in 8.29s", (10, 0, 0)),
    ("1 failed, 86 passed, 1 warning in 10.02s", (86, 1, 0)),
    ("2 failed, 3 passed, 1 skipped in 0.42s", (3, 2, 1)),
])
def test_the_shapes_are_read_from_the_text_alone(line, expected):
    assert totals([f"tests/test_z.py: {line}\n"]) == expected
