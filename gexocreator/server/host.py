"""Render host: small stdlib HTTP service so mobile/web clients can offload rendering.
POST /jobs {idea,lang,aspect,scenes,demo} -> {id}; GET /jobs/<id> -> status; GET /jobs/<id>/video -> mp4.
Set GEXO_HOST_TOKEN to require 'Authorization: Bearer <token>'."""
import json, os, threading, uuid, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ..core.project import Project
from ..core.pipeline import run_all

JOBS = {}


def _run(jid, body, root):
    j = JOBS[jid]
    try:
        p = Project(idea=body["idea"], lang=body.get("lang", "en"), aspect=body.get("aspect", "16:9"))
        def prog(s, f): j.update(stage=s, progress=round(f, 3))
        p = run_all(p, os.path.join(root, jid), bool(body.get("demo")), prog, int(body.get("scenes", 5)))
        j.update(status="done", video=p.video_path, project=os.path.join(root, jid, f"{p.id}.json"))
    except Exception as e:
        j.update(status="error", error=str(e)[:300])


def make_handler(root, token=None):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj=None, raw=None, ctype="application/json"):
            data = raw if raw is not None else json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

        def _auth(self):
            if token and self.headers.get("Authorization") != f"Bearer {token}":
                self._send(401, {"error": "unauthorized"}); return False
            return True

        def do_POST(self):
            if not self._auth(): return
            if self.path != "/jobs": return self._send(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                assert body.get("idea")
            except Exception:
                return self._send(400, {"error": "idea required"})
            jid = uuid.uuid4().hex[:12]
            JOBS[jid] = {"status": "running", "stage": "queued", "progress": 0}
            threading.Thread(target=_run, args=(jid, body, root), daemon=True).start()
            self._send(202, {"id": jid})

        def do_GET(self):
            if not self._auth(): return
            parts = self.path.strip("/").split("/")
            if parts[0] != "jobs" or len(parts) < 2 or parts[1] not in JOBS:
                return self._send(404, {"error": "not found"})
            j = JOBS[parts[1]]
            if len(parts) == 3 and parts[2] == "video":
                if j.get("status") != "done": return self._send(409, {"error": "not ready"})
                with open(j["video"], "rb") as f: return self._send(200, raw=f.read(), ctype="video/mp4")
            if len(parts) == 3 and parts[2] == "project":
                if j.get("status") != "done": return self._send(409, {"error": "not ready"})
                with open(j["project"], "rb") as f: return self._send(200, raw=f.read())
            self._send(200, {k: v for k, v in j.items() if k not in ("video", "project")})

        def log_message(self, *a): pass
    return H


def serve(host="127.0.0.1", port=8765, root=None):
    root = root or tempfile.mkdtemp(prefix="gexohost")
    tok = os.environ.get("GEXO_HOST_TOKEN")
    if host not in ("127.0.0.1", "localhost") and not tok:
        raise SystemExit("Refusing to listen on a public address without GEXO_HOST_TOKEN")
    srv = ThreadingHTTPServer((host, port), make_handler(root, os.environ.get("GEXO_HOST_TOKEN")))
    srv.serve_forever()


if __name__ == "__main__":
    serve(os.environ.get("GEXO_HOST", "127.0.0.1"), int(os.environ.get("GEXO_PORT", "8765")))
