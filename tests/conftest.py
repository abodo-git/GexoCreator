"""Shared state is cleared before every test.

gemini._COOL is the bench of models whose daily allowance is gone. It is module state: a test that
benches a voice leaves it benched for whatever runs next, so a card test could see a different offer
depending on the order the suite happened to run in - which is how three tests went red only when a
whole shard ran together. In the app the bench is loaded from settings and saved, which is right; in
the suite every test starts with an empty one.
"""
import os
import shutil
import tempfile

import pytest

# The suite runs in its own home, and this has to happen before the package is imported: config.HOME is read
# once, at import time, so a fixture would come too late and a test that provokes a failure on purpose would
# already have appended its traceback to the person's own log. Measured 2026-12-17 after a gate run: that log
# was 2.2 MB and its tail was all tests - a real failure cannot be found in it.
_SUITE_HOME = tempfile.mkdtemp(prefix="gexo-suite-home-")
os.environ["GEXO_HOME"] = _SUITE_HOME

from gexocreator.core import gemini  # noqa: E402  (after the home is set, on purpose)


def pytest_unconfigure(config):
    shutil.rmtree(_SUITE_HOME, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_bench():
    gemini._COOL.clear()
    yield
    gemini._COOL.clear()
