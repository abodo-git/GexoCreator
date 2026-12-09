"""Client for the render host: submit a job, poll, download the mp4."""
import json, time, urllib.error, urllib.request

from ..core import atomic


class RemoteInterrupted(RuntimeError):
    """The host restarted while the job was rendering. Nothing can be downloaded: the caller should
    offer to submit the job again rather than keep polling or pretend it is still running."""


def _req(base, path, token=None, data=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    r = urllib.request.Request(base.rstrip("/") + path, headers=h,
                               data=json.dumps(data).encode() if data is not None else None)
    return urllib.request.urlopen(r, timeout=60)


def render_remote(base, idea, out_path, token=None, lang="en", aspect="16:9", scenes=5,
                  demo=False, progress=None, poll=1.0, max_wait=1800, project_out=None, project=None):
    """Submit a render. With `project`, the host renders those exact scenes instead of scripting the
    idea again, so a re-render produces the same video rather than a different one."""
    body = {"idea": idea, "lang": lang, "aspect": aspect, "scenes": scenes, "demo": demo}
    if project is not None:
        from dataclasses import asdict
        body["project"] = asdict(project) if hasattr(project, "scenes") else project
    jid = json.loads(_req(base, "/jobs", token, body).read())["id"]
    t0 = time.time()
    misses = 0
    while time.time() - t0 < max_wait:
        try:
            st = json.loads(_req(base, f"/jobs/{jid}", token).read())
            misses = 0
        except urllib.error.HTTPError as e:
            if e.code == 404:   # the host came back without this job in its registry
                raise RemoteInterrupted("the host no longer knows this job; submit it again")
            raise
        except urllib.error.URLError:
            # the host is restarting or the link blipped: give it a few polls before giving up
            misses += 1
            if misses > 8:
                raise
            time.sleep(poll)
            continue
        if progress: progress(st.get("stage", ""), st.get("progress", 0))
        if st["status"] == "done": break
        if st["status"] == "error": raise RuntimeError(st.get("error", "remote render failed"))
        if st["status"] == "interrupted": raise RemoteInterrupted(st.get("error") or "interrupted")
        time.sleep(poll)
    else:
        raise TimeoutError("render host timed out")
    with _req(base, f"/jobs/{jid}/video", token) as r:
        video = r.read()
    atomic.write_bytes(out_path, video)
    if project_out:
        with _req(base, f"/jobs/{jid}/project", token) as r:
            atomic.write_bytes(project_out, r.read())
    return out_path
