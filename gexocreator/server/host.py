"""Render host: small stdlib HTTP service so mobile/web clients can offload rendering.
POST /jobs {idea,lang,aspect,scenes,demo} -> {id}; GET /jobs/<id> -> status; GET /jobs/<id>/video -> mp4.
Set GEXO_HOST_TOKEN to require 'Authorization: Bearer <token>'.

The job registry lives on disk (jobs.json, written atomically) so a restart does not lose the queue,
renders run on a bounded pool so N taps on a phone do not put N encodes on the CPU at once, and a job
that was mid-render when the process died comes back as 'interrupted' instead of looking alive.
"""
import json, os, queue, subprocess, threading, time, uuid, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ..core.project import Project, Scene
from ..core import naming
from ..core.pipeline import get_backend, run_all, stage_video, stage_voice

TERMINAL = ("done", "error", "interrupted")


def default_workers():
    """One render already spawns ffmpeg plus its own frame pool, so it counts for more than one core."""
    try:
        n = int(os.environ.get("GEXO_HOST_WORKERS", "0"))
    except ValueError:
        n = 0
    return n if n > 0 else max(1, (os.cpu_count() or 1) // 2)


def _finished_video(path):
    """True only for an mp4 that ffprobe can read a positive duration out of: a half-written file
    left by a killed process must not be handed to a client as a finished render."""
    if not path or not os.path.exists(path) or os.path.getsize(path) < 1024:
        return False
    if not _which("ffprobe"):
        return True
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                             capture_output=True, text=True, timeout=30).stdout
        return float(json.loads(out)["format"]["duration"]) > 0
    except Exception:
        return False


def _which(name):
    from shutil import which
    return which(name)


class JobStore:
    """Registry of jobs, persisted next to the renders. Every write is temp-file + rename, so a kill
    during a write leaves the previous registry intact instead of a truncated file that fails to parse."""

    def __init__(self, root):
        self.root = root
        self.path = os.path.join(root, "jobs.json")
        self.lock = threading.RLock()
        self.jobs = {}
        # set when a write failed: the dictionary is what clients are served, the file is for restart recovery
        self.save_failed = False
        os.makedirs(root, exist_ok=True)
        self._load()

    def _load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
            self.jobs = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            self.jobs = {}

    def _save(self):
        tmp = f"{self.path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(self.jobs, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def create(self, jid, body):
        with self.lock:
            self.jobs[jid] = {"id": jid, "status": "queued", "stage": "queued", "progress": 0.0,
                              "created": time.time(), "body": body}
            self._save()
            return self.view(jid)

    def update(self, jid, persist=True, **kw):
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                return
            j.update(kw)
            if persist:
                try:
                    self._save()
                except OSError:
                    # The client's view is this dictionary; jobs.json is for restart recovery. A disk that cannot
                    # be written must not turn a progress update into an exception inside a render worker - the
                    # thread dies, the queue is never served again, and every later job waits forever at "queued".
                    self.save_failed = True

    def view(self, jid):
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                return {}
            out = {k: v for k, v in j.items() if k not in ("video", "project", "body")}
            out["queued"] = j.get("status") == "queued"
            return out

    def recover(self):
        """Called once at startup. Returns the ids of jobs that never started, in submission order, so
        the caller can put them back in line once the pool is up: a job that was still waiting lost
        nothing, so the client should not have to submit it again. A job that was mid-render cannot
        resume and is marked interrupted, and only what really finished on disk is marked done."""
        requeue = []
        with self.lock:
            changed = False
            for jid, j in sorted(self.jobs.items(), key=lambda kv: kv[1].get("created", 0)):
                if j.get("status") in TERMINAL:
                    continue
                if j.get("status") == "queued":
                    j.update(stage="queued", progress=0.0)
                    requeue.append(jid)
                    changed = True
                    continue
                vid = j.get("video") or ""
                if not _finished_video(vid):
                    candidates = [os.path.join(self.root, jid, x) for x in
                                  (os.listdir(os.path.join(self.root, jid)) if os.path.isdir(os.path.join(self.root, jid)) else [])
                                  if x.endswith(".mp4")]
                    vid = next((c for c in candidates if _finished_video(c)), "")
                if vid:
                    j.update(status="done", stage="video", progress=1.0, video=vid)
                else:
                    j.update(status="interrupted", stage="interrupted",
                             error="host restarted while this job was rendering; submit it again")
                changed = True
            if changed:
                self._save()
        return requeue


def project_from_payload(d):
    """Rebuild a project from a job payload. The audio never travels with it: the host narrates every
    scene itself, from a cache keyed on the text, so a re-render can never play old audio under new words."""
    from dataclasses import fields
    d = dict(d or {})
    scenes = [Scene(**s) for s in d.pop("scenes", [])]
    for sc in scenes:
        sc.audio_path = ""
        sc.duration = 0.0
    keep = {f.name for f in fields(Project)} - {"scenes", "video_path"}
    return Project(scenes=scenes, **{k: v for k, v in d.items() if k in keep})


class RenderPool:
    """A fixed set of workers pulling from a real queue, so 'queued' means waiting for a worker."""

    def __init__(self, store, root, workers=None):
        self.store, self.root = store, root
        self.workers = workers or default_workers()
        self.q = queue.Queue()
        self.threads = []
        for i in range(self.workers):
            t = threading.Thread(target=self._loop, name=f"render-{i}", daemon=True)
            t.start()
            self.threads.append(t)

    def submit(self, jid):
        self.q.put(jid)

    def _loop(self):
        while True:
            jid = self.q.get()
            try:
                self._run(jid)
            except Exception as e:  # never let a worker die on one bad job
                try:
                    self.store.update(jid, status="error", stage="error", error=str(e)[:300])
                except Exception:
                    pass          # recording the failure must not be the thing that kills the worker
            finally:
                self.q.task_done()

    def _run(self, jid):
        body = (self.store.jobs.get(jid) or {}).get("body") or {}
        exact = bool(body.get("project"))
        self.store.update(jid, status="running", stage="voice" if exact else "script", progress=0.0)
        state = {"stage": None, "p": -1.0}

        def prog(stage, frac):
            # A stage that cannot measure itself reports None (the script is one request). The wire keeps a
            # number - a job's progress is a float on the host's side - so None lands here as 0.0 and the
            # stage name carries the meaning. Measured 2026-12-17: without this, a host render died on
            # `float() argument must be ... not 'NoneType'` and the job went to status "error".
            frac = round(float(0.0 if frac is None else frac), 3)
            # keep the live view current on every tick, but only pay for a disk write on stage
            # changes and 5% steps: a long render ticks about once a second
            persist = stage != state["stage"] or frac - state["p"] >= 0.05 or frac >= 1.0
            state["stage"], state["p"] = stage, frac
            self.store.update(jid, persist=persist, stage=stage, progress=frac)

        workdir = os.path.join(self.root, jid)
        if exact:
            # render these scenes as given: no re-scripting, so the video matches what the client holds
            p = project_from_payload(body["project"])
            backend = get_backend(bool(body.get("demo")))
            stage_voice(p, backend, workdir, lambda f: prog("voice", f),
                        cache_dir=os.path.join(self.root, "voice-cache"))
            stage_video(p, workdir, lambda f: prog("video", f))
            naming.save_project(p, workdir)
        else:
            p = Project(idea=body["idea"], lang=body.get("lang", "en"), aspect=body.get("aspect", "16:9"))
            p = run_all(p, workdir, bool(body.get("demo")), prog, int(body.get("scenes", 5)))
        self.store.update(jid, status="done", stage="video", progress=1.0, video=p.video_path,
                          project=naming.project_file(p, workdir))


def make_handler(root, token=None, pool=None):
    store = (pool.store if pool else None) or JobStore(root)
    if pool is None:
        pool = RenderPool(store, root)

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
            # A job the host cannot write down must be refused with an answer. Uncaught, the exception closed the
            # connection with no response at all, and the app could not tell that apart from an unreachable host or
            # a status call that failed - it had no way to know whether to submit the render again.
            try:
                store.create(jid, body)
            except OSError as e:
                return self._send(503, {"error": f"the host could not record the job: {e.strerror or e}"})
            pool.submit(jid)
            self._send(202, {"id": jid})

        def do_GET(self):
            if not self._auth(): return
            parts = self.path.strip("/").split("/")
            if parts[0] != "jobs" or len(parts) < 2:
                return self._send(404, {"error": "not found"})
            j = store.view(parts[1])
            if not j:
                return self._send(404, {"error": "not found"})
            if len(parts) == 3 and parts[2] in ("video", "project"):
                if j.get("status") != "done":
                    return self._send(409, {"error": "not ready", "status": j.get("status")})
                path = store.jobs[parts[1]].get(parts[2])
                if not path or not os.path.exists(path):
                    return self._send(410, {"error": "file gone"})
                with open(path, "rb") as f:
                    return self._send(200, raw=f.read(), ctype="video/mp4" if parts[2] == "video" else "application/json")
            self._send(200, j)

        def log_message(self, *a): pass
    return H


def serve(host="127.0.0.1", port=8765, root=None):
    root = root or tempfile.mkdtemp(prefix="gexohost")
    tok = os.environ.get("GEXO_HOST_TOKEN")
    if host not in ("127.0.0.1", "localhost") and not tok:
        raise SystemExit("Refusing to listen on a public address without GEXO_HOST_TOKEN")
    store = JobStore(root)
    requeue = store.recover()
    pool = RenderPool(store, root)
    for jid in requeue:      # submission order, after the workers exist
        pool.submit(jid)
    srv = ThreadingHTTPServer((host, port), make_handler(root, tok, pool))
    srv.serve_forever()


if __name__ == "__main__":
    serve(os.environ.get("GEXO_HOST", "127.0.0.1"), int(os.environ.get("GEXO_PORT", "8765")))
