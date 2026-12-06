import json, os, threading, time, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from gexocreator.server.host import make_handler

def test_host_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(str(tmp_path), "tok"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    def req(path, data=None, auth=True):
        r = urllib.request.Request(base + path, data=json.dumps(data).encode() if data else None,
                                   headers={"Authorization": "Bearer tok"} if auth else {})
        return urllib.request.urlopen(r)
    try:
        req("/jobs", {"idea": "x"}, auth=False); assert False
    except urllib.error.HTTPError as e:
        assert e.code == 401
    jid = json.loads(req("/jobs", {"idea": "cats", "demo": True, "scenes": 2}).read())["id"]
    for _ in range(180):
        st = json.loads(req(f"/jobs/{jid}").read())
        if st["status"] in ("done", "error", "interrupted"): break
        time.sleep(1)
    assert st["status"] == "done", st
    data = req(f"/jobs/{jid}/video").read()
    assert data[4:8] == b"ftyp"
    srv.shutdown()


def test_client(tmp_path, monkeypatch):
    from gexocreator.server.client import render_remote
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(str(tmp_path / "h"), None))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = render_remote(f"http://127.0.0.1:{srv.server_port}", "dogs", str(tmp_path / "o.mp4"), demo=True, scenes=2, project_out=str(tmp_path / "p.json"))
    assert open(out, "rb").read()[4:8] == b"ftyp"
    import json as _j; assert _j.load(open(tmp_path / "p.json"))["scenes"]
    srv.shutdown()


def test_host_errors(tmp_path):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(str(tmp_path), None))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    def code(path, data=None):
        try:
            urllib.request.urlopen(urllib.request.Request(base + path, data=data)); return 200
        except urllib.error.HTTPError as e:
            return e.code
    assert code("/jobs", b"{}") == 400
    assert code("/jobs/nope") == 404
    assert code("/other") == 404
    srv.shutdown()


def test_registry_survives_a_restart(tmp_path):
    from gexocreator.server.host import JobStore
    a = JobStore(str(tmp_path))
    a.create("j1", {"idea": "x"})
    a.update("j1", stage="video", progress=0.4)
    b = JobStore(str(tmp_path))          # a fresh process reading the same root
    assert b.view("j1")["stage"] == "video" and b.view("j1")["status"] == "queued"


def test_recover_marks_unfinished_jobs_interrupted(tmp_path):
    from gexocreator.server.host import JobStore
    a = JobStore(str(tmp_path))
    a.create("j1", {"idea": "x"}); a.update("j1", status="running", stage="video")
    a.create("j2", {"idea": "y"}); a.update("j2", status="done", stage="video", video="")
    b = JobStore(str(tmp_path)); assert b.recover() == []
    assert b.view("j1")["status"] == "interrupted" and "again" in b.view("j1")["error"]
    assert b.view("j2")["status"] == "done"       # terminal jobs are left alone


def test_recover_keeps_a_finished_video(tmp_path):
    from gexocreator.server.host import JobStore
    d = tmp_path / "j1"; d.mkdir()
    mp4 = d / "out.mp4"
    import subprocess
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.2",
                    "-pix_fmt", "yuv420p", str(mp4)], check=True)
    a = JobStore(str(tmp_path))
    a.create("j1", {"idea": "x"}); a.update("j1", status="running", stage="video")
    a.recover()
    assert a.view("j1")["status"] == "done"


def test_pool_runs_no_more_than_its_workers(tmp_path, monkeypatch):
    from gexocreator.server import host as H
    from gexocreator.core.project import Project
    live, peak, done = [], [], []
    lock = __import__("threading").Lock()

    def fake_run_all(p, workdir, demo, prog, n, on_fallback=None):
        with lock:
            live.append(1); peak.append(len(live))
        time.sleep(0.25)
        with lock:
            live.pop(); done.append(p.idea)
        p.video_path = os.path.join(workdir, "v.mp4")
        return p

    monkeypatch.setattr(H, "run_all", fake_run_all)
    store = H.JobStore(str(tmp_path))
    pool = H.RenderPool(store, str(tmp_path), workers=2)
    for i in range(5):
        store.create(f"j{i}", {"idea": f"x{i}"})
        pool.submit(f"j{i}")
    for _ in range(100):
        if len(done) == 5: break
        time.sleep(0.1)
    assert len(done) == 5 and max(peak) == 2
    assert all(store.view(f"j{i}")["status"] == "done" for i in range(5))


def test_recover_requeues_jobs_that_never_started(tmp_path):
    """A job still waiting for a worker lost nothing when the host died, so it goes back in line in
    submission order instead of asking the client to submit it again."""
    from gexocreator.server.host import JobStore
    a = JobStore(str(tmp_path))
    a.create("j1", {"idea": "one"}); a.create("j2", {"idea": "two"}); a.create("j3", {"idea": "three"})
    a.update("j3", status="running", stage="video")
    b = JobStore(str(tmp_path)); requeue = b.recover()
    assert requeue == ["j1", "j2"]                       # submission order, and only the ones that never began
    assert b.view("j1")["status"] == "queued" and b.view("j2")["status"] == "queued"
    assert b.view("j3")["status"] == "interrupted"
    assert b.jobs["j1"]["body"]["idea"] == "one"          # the payload is on disk, so no client needed


def test_client_reports_an_interrupted_job(tmp_path, monkeypatch):
    """A job the host lost mid-render must reach the UI as a state it can act on, not as a poll loop
    that runs until the timeout."""
    import pytest
    from gexocreator.server import client

    class R:
        def __init__(self, obj): self.obj = obj
        def read(self): return json.dumps(self.obj).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    seq = [{"id": "j1"}, {"status": "running", "stage": "video", "progress": 0.4},
           {"status": "interrupted", "error": "host restarted while this job was rendering"}]
    calls = {"n": 0}

    def fake_req(base, path, token=None, data=None):
        o = seq[min(calls["n"], len(seq) - 1)]; calls["n"] += 1
        return R(o)

    monkeypatch.setattr(client, "_req", fake_req)
    with pytest.raises(client.RemoteInterrupted):
        client.render_remote("http://127.0.0.1:1", "x", str(tmp_path / "o.mp4"), poll=0.01, max_wait=5)


def test_client_retries_a_blipped_link(tmp_path, monkeypatch):
    import urllib.error
    from gexocreator.server import client

    class R:
        def __init__(self, obj): self.obj = obj
        def read(self): return json.dumps(self.obj).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    seq = [{"id": "j1"}, "drop", "drop", {"status": "running", "stage": "voice", "progress": 0.5},
           {"status": "done"}, b"ftypDATA"]
    calls = {"n": 0}

    def fake_req(base, path, token=None, data=None):
        o = seq[min(calls["n"], len(seq) - 1)]; calls["n"] += 1
        if o == "drop":
            raise urllib.error.URLError("connection refused")
        if isinstance(o, bytes):
            import io
            return io.BytesIO(o)
        return R(o)

    monkeypatch.setattr(client, "_req", fake_req)
    out = client.render_remote("http://127.0.0.1:1", "x", str(tmp_path / "o.mp4"), poll=0.01)
    assert open(out, "rb").read() == b"ftypDATA"


def test_host_renders_the_scenes_it_is_given(tmp_path, monkeypatch):
    """Exact-scenes mode: the host renders the project it is handed instead of scripting the idea, and
    it narrates every scene itself so the audio always matches the text."""
    from dataclasses import asdict
    from gexocreator.core.project import Project, Scene
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    root = tmp_path / "h"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(str(root), None))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    proj = Project(id="keepme", idea="x", title="My exact title", lang="en", aspect="16:9",
                   scenes=[Scene(title="Scene A", narration="alpha beta"),
                           Scene(title="Scene B", narration="gamma delta")])
    body = json.dumps({"idea": "x", "demo": True, "scenes": 2, "project": asdict(proj)}).encode()
    jid = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/jobs", data=body)).read())["id"]
    for _ in range(180):
        st = json.loads(urllib.request.urlopen(f"{base}/jobs/{jid}").read())
        if st["status"] in ("done", "error", "interrupted"): break
        time.sleep(1)
    assert st["status"] == "done", st
    raw = urllib.request.urlopen(f"{base}/jobs/{jid}/project").read()
    p = json.loads(raw)
    assert [s["title"] for s in p["scenes"]] == ["Scene A", "Scene B"]
    assert p["title"] == "My exact title" and p["id"] == "keepme"
    assert all(s["duration"] > 0 for s in p["scenes"])
    assert len(os.listdir(root / "voice-cache")) == 2
    srv.shutdown()
