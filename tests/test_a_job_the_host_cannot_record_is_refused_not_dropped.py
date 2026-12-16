"""A host that cannot record a job must say so, not drop the connection.

do_POST calls store.create(jid, body), which writes jobs.json, with nothing catching a failure. On a full disk the
exception escapes the request handler, http.server closes the connection with no response, and the app that
submitted the render sees a connection error - which it cannot tell apart from "the host is unreachable" or "the
render is running and the status call failed". The host answered nothing, and the person waiting on the render has
no way to know whether to submit again.
"""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from gexocreator.server import host


def test_a_job_that_cannot_be_recorded_gets_an_answer(tmp_path):
    store = host.JobStore(str(tmp_path))
    store.create("warm", {"idea": "x"})                  # a real write first, so the store is healthy

    def boom():
        raise OSError(28, "No space left on device")

    store._save = boom                                    # the disk is full from here on
    pool = host.RenderPool(store, str(tmp_path), workers=1)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), host.make_handler(str(tmp_path), "tok", pool=pool))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    try:
        req = urllib.request.Request(base + "/jobs", data=json.dumps({"idea": "cats"}).encode(),
                                     headers={"Authorization": "Bearer tok"})
        try:
            urllib.request.urlopen(req)
            assert False, "the host accepted a job it could not record"
        except urllib.error.HTTPError as e:
            assert e.code == 503, f"expected a refusal, got HTTP {e.code}"
            said = json.loads(e.read().decode() or "{}")
            # the words, not a substring: dropping the reason from the host's sentence must fail this
            assert said.get("error") == "the host could not record the job: No space left on device", said
    finally:
        srv.shutdown()
