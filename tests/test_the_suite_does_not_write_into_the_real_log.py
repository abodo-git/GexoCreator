"""The suite's induced failures stay out of the person's own error log.

Measured 2026-12-17 after a full gate run: `~/.gexocreator/errors.log` was 2.2 MB, and its tail was nothing
but tests - "PermissionError: [Errno 13] Permission denied", "FileNotFoundError: no such file: out/abc.mp4",
"Exception: HTTP 401 rejected" - all stamped 23:13:13, the minute the unit gate was running. The app writes
that file so a person can read what actually went wrong; a real failure now arrives underneath thousands of
failures the suite made on purpose and cannot be found.

The app is right to write its own log in its own home. What is wrong is the suite running in that home: every
test that provokes a failure to check the sentence on the card appends its traceback to the file the person
opens when the app misbehaves. So the suite gives itself a throwaway home before the package is imported, and
these tests hold it to that.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import config          # noqa: E402
from gexocreator.core.errors import log_error  # noqa: E402


def _real_home():
    return os.path.join(os.path.expanduser("~"), ".gexocreator")


def test_the_suite_is_not_running_in_the_persons_home():
    assert os.path.abspath(config.HOME) != os.path.abspath(_real_home()), (
        f"the suite is running in the person's own home ({config.HOME}), so every failure a test provokes on "
        "purpose is appended to the log they open when the app really breaks")


def test_a_failure_a_test_provokes_does_not_reach_the_real_log():
    real = os.path.join(_real_home(), "errors.log")
    before = os.path.getsize(real) if os.path.exists(real) else 0
    log_error(RuntimeError("a failure this test provoked on purpose"), "test")
    after = os.path.getsize(real) if os.path.exists(real) else 0
    assert after == before, (
        f"a failure a test provoked on purpose grew the person's real error log by {after - before} bytes")
