"""One failed write must not kill a render worker and leave every later job waiting forever.

RenderPool._loop catches an exception from a job and then calls self.store.update(jid, status="error") to record
it. update() writes jobs.json with no guard, so when the disk is the thing that failed - the same full disk that
broke the job - that second write raises inside the except clause, the worker thread dies, and the queue is never
served again: every job submitted afterwards sits at "queued" and every client polls a job that will never move.
"""
import time

from gexocreator.server import host


def _boom():
    raise OSError(28, "No space left on device")


def test_the_client_view_stays_true_when_the_disk_cannot_be_written(tmp_path, monkeypatch):
    store = host.JobStore(str(tmp_path))
    store.create("a", {"idea": "x"})
    monkeypatch.setattr(store, "_save", _boom)
    store.update("a", status="error", error="the render failed")     # must not raise
    assert store.jobs["a"]["status"] == "error"
    assert store.jobs["a"]["error"] == "the render failed"


def test_a_worker_survives_a_job_that_fails_and_a_store_that_cannot_be_written(tmp_path, monkeypatch):
    store = host.JobStore(str(tmp_path))
    store.create("a", {"idea": "x"})
    store.create("b", {"idea": "y"})
    monkeypatch.setattr(store, "_save", _boom)
    pool = host.RenderPool(store, str(tmp_path), workers=1)

    ran = []

    def run(jid):
        ran.append(jid)
        if jid == "a":
            raise RuntimeError("this job is broken")
        store.update(jid, status="done")

    monkeypatch.setattr(pool, "_run", run)
    pool.submit("a"); pool.submit("b")
    # a bounded wait, not q.join(): today the worker dies on the first job and join() never returns, which is a
    # hang rather than a failure anyone can read
    deadline = time.time() + 5
    while time.time() < deadline and len(ran) < 2:
        time.sleep(0.02)

    assert ran == ["a", "b"], f"the worker died after the first job: {ran}"
    assert store.jobs["a"]["status"] == "error", store.jobs["a"]
    assert store.jobs["b"]["status"] == "done", store.jobs["b"]
