#!/usr/bin/env python3
"""Total the per-file lines the unit job prints, and say whether any file failed.

This used to be an awk one-liner in the workflow, and it was wrong in the way that matters most: it printed
"passed 303, failed 0" while a file in the same log read "1 failed, 86 passed". A summary that cannot report a
failure is worse than no summary, because it is the line people read.

So the parser is a file with tests, not a shell expression. The shapes it reads are real pytest summary lines,
kept as fixtures in tests/test_ci_counts.py:

    tests/test_a.py: 10 passed in 8.29s
    tests/test_ui.py: 1 failed, 86 passed, 1 warning in 10.02s
    tests/test_x.py: 2 failed, 3 passed, 1 skipped in 0.42s

Number before the word, comma-separated, and a trailing "1 warning" that must not be counted as anything.
"""
from __future__ import annotations

import re
import sys

COUNT = re.compile(r"(\d+)\s+(passed|failed|error|errors|skipped|xfailed|xpassed|deselected|warning|warnings)")


def totals(lines) -> tuple[int, int, int]:
    """(passed, failed, skipped) summed over per-file summary lines.

    `error` counts as a failure: a file that errors out has not passed, and the caller uses this to decide
    whether the run is red. Warnings and deselected are counted as neither.
    """
    passed = failed = skipped = 0
    for line in lines:
        for number, word in COUNT.findall(line):
            n = int(number)
            if word == "passed" or word == "xpassed":
                passed += n
            elif word in ("failed", "error", "errors", "xfailed"):
                failed += n
            elif word == "skipped":
                skipped += n
    return passed, failed, skipped


def main(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        passed, failed, skipped = totals(f)
    print(f"passed {passed}, failed {failed}, skipped {skipped}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "unit.log"))
