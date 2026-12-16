"""The write table in the doc must be what the census prints, not what someone typed.

A generated table that nothing checks drifts exactly like a hand-written one, just more quietly: the block gets
edited by hand during a fix, or the census grows a primitive and nobody re-runs it. This fails on any difference,
with the first differing line named so the fix is one command.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import write_census  # noqa: E402


def _block():
    with open(write_census.DOC, encoding="utf-8") as f:
        text = f.read()
    i, j = text.find(write_census.START), text.find(write_census.END)
    assert i >= 0 and j > i, f"the census markers are missing from {write_census.DOC}"
    return text[i + len(write_census.START):j].strip()


def test_the_doc_table_is_what_the_census_prints():
    want = write_census.markdown().strip()
    got = _block()
    assert got == want, (
        "the write table in docs/VERIFICATION.md is not what the census prints; run "
        "`python3 tools/write_census.py --write-doc`\n"
        + "\n".join(f"  doc: {a}\n  now: {b}" for a, b in zip(got.splitlines(), want.splitlines()) if a != b)[:1500]
        + (f"\n  (doc has {len(got.splitlines())} lines, the census prints {len(want.splitlines())})"
           if len(got.splitlines()) != len(want.splitlines()) else ""))


def test_the_numbers_in_the_prose_match_the_table():
    """The sentence above the table quotes the same three numbers; it must not become the stale one."""
    with open(write_census.DOC, encoding="utf-8") as f:
        text = f.read()
    first = write_census.markdown().splitlines()[0]           # "70 write sites in 15 files, ..."
    m = re.match(r"(\d+) write sites in (\d+) files", first)
    assert m, first
    total, files = m.group(1), m.group(2)
    assert f"{total} write sites in {files} files" in text, (
        f"the doc's prose does not say {total} sites in {files} files")
