"""A harness that does not reap its own children leaves processes behind, and nothing notices.

Measured 2026-12-11: an app server started by a browser cell was still listening on port 42627 long after the
cell ended, and only a manual sweep found it. A count of reaped children can pass while one survives; the
condition has to be "every child this cell started is gone", checked inside the teardown that is supposed to
have reaped them, so it fails loudly on the first one left behind.
"""
import subprocess
import time

from tools import reap


def _parent_with_a_child():
    """A process with one live child, in its own session so the whole family can be killed at the end."""
    p = subprocess.Popen(["sh", "-c", "sleep 60 & sleep 60"], start_new_session=True)
    for _ in range(50):
        if reap.children(p.pid):
            break
        time.sleep(0.05)
    return p


def test_children_are_found():
    p = _parent_with_a_child()
    try:
        kids = reap.children(p.pid)
        assert kids, "the checker found no child of a process that has one"
        assert all(isinstance(pid, int) for pid, _ in kids), kids
    finally:
        _kill(p)


def test_a_left_behind_child_fails_the_teardown():
    p = _parent_with_a_child()
    try:
        before = reap.children(p.pid)
        p.kill()                      # the parent dies, exactly as a harness's server does
        p.wait(timeout=10)
        left = reap.alive(before)
        assert left, "a child outlived its parent and the checker did not see it"
        try:
            reap.assert_reaped(before, what="the app server")
        except AssertionError as exc:
            assert "app server" in str(exc) and str(left[0][0]) in str(exc), str(exc)
        else:
            raise AssertionError("a left-behind child did not fail the teardown")
    finally:
        _kill(p)


def test_a_reaped_cell_passes_the_teardown():
    p = _parent_with_a_child()
    try:
        before = reap.children(p.pid)
        _kill(p)
        reap.assert_reaped(before, what="the app server")
    finally:
        _kill(p)


def _kill(p):
    import os
    import signal
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        p.wait(timeout=10)
    except Exception:
        pass
