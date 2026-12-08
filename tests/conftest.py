"""Shared state is cleared before every test.

gemini._COOL is the bench of models whose daily allowance is gone. It is module state: a test that
benches a voice leaves it benched for whatever runs next, so a card test could see a different offer
depending on the order the suite happened to run in - which is how three tests went red only when a
whole shard ran together. In the app the bench is loaded from settings and saved, which is right; in
the suite every test starts with an empty one.
"""
import pytest

from gexocreator.core import gemini


@pytest.fixture(autouse=True)
def _clean_bench():
    gemini._COOL.clear()
    yield
    gemini._COOL.clear()
