"""A render host that answers the way the real one does, in a thread.

The allowlist carried three states as "needs a render host" and treated that as a fact about the app. It was
a fact about the harness: the protocol is four plain HTTP endpoints - submit, poll, video, project - so a host
that answers them is a small class and a thread, and the states stop being unreachable.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class StubHost:
    """`queued_polls` polls say "queued", then `outcome` decides how the job ends."""

    def __init__(self, queued_polls: int = 3, outcome: str = "done", error: str = "",
                 project_bytes: bytes = b"{}", video_bytes: bytes = b"\x00\x00\x00\x18ftypmp42",
                 first_poll_delay: float = 0.0):
        self.queued_polls = queued_polls
        self.outcome = outcome
        self.error = error
        self.project_bytes = project_bytes
        self.video_bytes = video_bytes
        # a host that takes a moment to answer the first poll leaves the app's own "writing the script" line
        # on screen long enough to be read - which is what the local demo run shows for a fraction of a frame
        self.first_poll_delay = first_poll_delay
        self.polls = 0
        self.submitted = []
        host = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):     # a stub host must not fill the test output
                pass

            def _send(self, code: int, body, ctype: str = "application/json"):
                if isinstance(body, str):
                    body = body.encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/jobs":
                    host.submitted.append(body)
                    self._send(200, json.dumps({"id": "job-1"}))
                else:
                    self._send(404, "{}")

            def do_GET(self):
                if self.path == "/jobs/job-1":
                    host.polls += 1
                    if host.polls == 1 and host.first_poll_delay:
                        time.sleep(host.first_poll_delay)
                    if host.polls <= host.queued_polls:
                        self._send(200, json.dumps({"status": "running", "stage": "queued", "progress": 0}))
                    elif host.outcome == "interrupted":
                        self._send(200, json.dumps({"status": "interrupted", "error": host.error}))
                    elif host.outcome == "error":
                        self._send(200, json.dumps({"status": "error", "error": host.error}))
                    else:
                        self._send(200, json.dumps({"status": "done", "stage": "video", "progress": 1}))
                elif self.path == "/jobs/job-1/video":
                    self._send(200, host.video_bytes, "video/mp4")
                elif self.path == "/jobs/job-1/project":
                    self._send(200, host.project_bytes)
                else:
                    self._send(404, "{}")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()
