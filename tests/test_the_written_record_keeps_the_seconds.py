"""The seconds a call measured survive into the project record instead of being dropped on the way.

Measured 2026-12-18, live: the backend kept "seconds" for the script call, and the project written to disk had
the model and the tokens and no seconds at all. pricing.measured() rebuilds every row from a fixed set of keys,
so the measurement was thrown away one layer below the place it was taken - the record would have gone on being
unable to answer where a run's time went, while looking like it had been fixed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import pricing                     # noqa: E402

CALL = {"kind": "script", "model": "m-1", "seconds": 11.03, "promptTokenCount": 10,
        "candidatesTokenCount": 20, "totalTokenCount": 30}


def test_the_seconds_are_in_the_written_row():
    rows = pricing.measured([CALL])
    assert rows and rows[0].get("seconds") == 11.03, rows


def test_a_row_without_seconds_does_not_invent_one():
    rows = pricing.measured([{k: v for k, v in CALL.items() if k != "seconds"}])
    assert rows and "seconds" not in rows[0], rows
