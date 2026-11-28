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
        if st["status"] != "running": break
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
