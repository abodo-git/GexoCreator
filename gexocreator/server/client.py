"""Client for the render host: submit a job, poll, download the mp4."""
import json, time, urllib.request


def _req(base, path, token=None, data=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    r = urllib.request.Request(base.rstrip("/") + path, headers=h,
                               data=json.dumps(data).encode() if data is not None else None)
    return urllib.request.urlopen(r, timeout=60)


def render_remote(base, idea, out_path, token=None, lang="en", aspect="16:9", scenes=5,
                  demo=False, progress=None, poll=1.0, max_wait=1800, project_out=None):
    jid = json.loads(_req(base, "/jobs", token, {"idea": idea, "lang": lang, "aspect": aspect,
                                                 "scenes": scenes, "demo": demo}).read())["id"]
    t0 = time.time()
    while time.time() - t0 < max_wait:
        st = json.loads(_req(base, f"/jobs/{jid}", token).read())
        if progress: progress(st.get("stage", ""), st.get("progress", 0))
        if st["status"] == "done": break
        if st["status"] == "error": raise RuntimeError(st.get("error", "remote render failed"))
        time.sleep(poll)
    else:
        raise TimeoutError("render host timed out")
    with _req(base, f"/jobs/{jid}/video", token) as r, open(out_path, "wb") as f:
        f.write(r.read())
    if project_out:
        with _req(base, f"/jobs/{jid}/project", token) as r, open(project_out, "wb") as f:
            f.write(r.read())
    return out_path
