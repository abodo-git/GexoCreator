import datetime, json, os
from gexocreator.core.project import Project
from gexocreator.publish import export, http, manager, direct


def proj(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", caption_text="c" * 300, hashtags=["#a", "#b"], video_path=str(v), aspect="16:9")


def test_caption_limit_x(tmp_path):
    assert len(export.fit_caption("x", "c" * 300, ["#a"])) <= 280


def test_export_and_ics(tmp_path):
    p = proj(tmp_path)
    r = manager.publish(p, "tiktok", str(tmp_path / "o"), seconds=30)
    assert r["status"] == "exported" and os.path.exists(r["reminder"])
    assert "aspect" in open(os.path.join(r["detail"], "spec.json")).read()
    assert "BEGIN:VALARM" in open(r["reminder"]).read()


def test_direct_telegram_and_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("GEXO_HOME", str(tmp_path / "h"))
    from gexocreator.core import config; config.HOME = str(tmp_path / "h")
    manager.link("telegram", {"bot_token": "t", "chat_id": "1"})
    p = proj(tmp_path)
    monkeypatch.setattr(http, "request", lambda *a, **k: (200, {"ok": True, "result": {"message_id": 7}}))
    assert manager.publish(p, "telegram", str(tmp_path / "o"))["detail"] == "telegram:7"
    def boom(*a, **k): raise http.HttpError("HTTP 500")
    monkeypatch.setattr(http, "request", boom)
    r = manager.publish(p, "telegram", str(tmp_path / "o"))
    # 2026-12-17: a 500 is not a refusal. The platform may have accepted the post before failing, so the row
    # reads "uncertain" - may or may not have gone out - instead of "exported", which invited a second post.
    # The pack is still made, because the work must survive whatever happened.
    assert r["status"] == "uncertain", r
    assert "500" in r["error"]
    assert os.path.exists(os.path.join(r["pack"], "video.mp4")), r


def test_export_layout_flat(tmp_path):
    p = proj(tmp_path)
    r = manager.publish(p, "tiktok", str(tmp_path / "o"))
    assert sorted(os.listdir(r["detail"])) == ["caption.txt", "reminder.ics", "spec.json", "video.mp4"]


def test_youtube_and_facebook_flow(tmp_path, monkeypatch):
    from gexocreator.core import config; config.HOME = str(tmp_path / "h")
    manager.link("youtube", {"client_id": "a", "client_secret": "b", "refresh_token": "c"})
    manager.link("facebook", {"page_id": "9", "page_token": "t"})
    p = proj(tmp_path)
    calls = []
    def req(m, url, h=None, d=None, timeout=0):
        calls.append((m, url.split("?")[0]))
        if "oauth2" in url: return 200, {"access_token": "x"}
        if m == "PUT": return 200, {"id": "VID1"}
        return 200, {"id": "FB1"}
    monkeypatch.setattr(http, "request", req)
    monkeypatch.setattr(http, "request_with_headers", lambda *a, **k: (200, "https://upload/loc"))
    assert manager.publish(p, "youtube", str(tmp_path / "o"))["detail"] == "https://youtu.be/VID1"
    assert manager.publish(p, "facebook", str(tmp_path / "o"))["detail"] == "facebook:FB1"
    assert ("PUT", "https://upload/loc") in calls


def test_bluesky_flow(tmp_path, monkeypatch):
    import json
    from gexocreator.core import config; config.HOME = str(tmp_path / "h")
    manager.link("bluesky", {"handle": "a.bsky.social", "app_password": "x"})
    p = proj(tmp_path)
    sent = []
    def req(m, url, h=None, d=None, timeout=0):
        sent.append(url.rsplit(".", 1)[-1])
        if url.endswith("createSession"): return 200, {"accessJwt": "j", "did": "did:plc:1"}
        if url.endswith("uploadBlob"): return 200, {"blob": {"ref": "r"}}
        rec = json.loads(d)["record"]; assert rec["embed"]["aspectRatio"] == {"width": 16, "height": 9} and len(rec["text"]) <= 300
        return 200, {"uri": "at://did:plc:1/app.bsky.feed.post/3"}
    monkeypatch.setattr(http, "request", req)
    assert manager.publish(p, "bluesky", str(tmp_path / "o"))["detail"].startswith("at://")
    assert sent == ["createSession", "uploadBlob", "createRecord"]


def test_export_checks_the_real_video_length(tmp_path, monkeypatch):
    """The per-platform length limit was never checked: the app always passed 0 seconds."""
    p = proj(tmp_path)
    monkeypatch.setattr(manager, "video_seconds", lambda path: 75.0)
    r = manager.publish(p, "snapchat", str(tmp_path / "o"))
    assert {"kind": "length", "seconds": 75, "max": 60} in r["checks"]
    assert "75s" in open(os.path.join(r["detail"], "spec.json")).read()


def test_reminder_ics_escapes_and_folds_a_long_title(tmp_path):
    ics = export.reminder_ics(Project(id="p1", title='Five tips, "quick" ones; ' + "very long " * 12), "x",
                              datetime.datetime(2026, 12, 5, 20, 0))
    assert "\\," in ics and "\\;" in ics, "a comma or semicolon in the title must be escaped"
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n")), "ICS lines fold at 75 octets"
    assert "\r\n " in ics


def test_every_direct_publisher_reports_a_rejected_login(tmp_path, monkeypatch):
    """Bad credentials must come back as a clear reason, not a traceback, for every direct platform."""
    from gexocreator.core import config; config.HOME = str(tmp_path / "h")
    manager.link("telegram", {"bot_token": "t", "chat_id": "1"})
    manager.link("mastodon", {"instance_url": "https://m.example", "access_token": "t"})
    manager.link("wordpress", {"site_url": "https://w.example", "username": "u", "app_password": "p"})
    manager.link("youtube", {"client_id": "a", "client_secret": "b", "refresh_token": "c"})
    manager.link("bluesky", {"handle": "h.example", "app_password": "p"})
    p = proj(tmp_path)
    def reject(*a, **k):
        # what the transport raises now: a typed refusal, not a message that happens to say 401
        raise http.AuthError("HTTP 401: Unauthorized", code=401)
    monkeypatch.setattr(http, "request", reject)
    monkeypatch.setattr(http, "request_with_headers", reject)
    for pid in ("telegram", "mastodon", "wordpress", "youtube", "bluesky"):
        r = manager.publish(p, pid, str(tmp_path / "o" / pid))
        assert r["status"] == "exported", pid
        assert "401" in r["error"], (pid, r["error"])
        assert os.path.exists(os.path.join(r["detail"], "video.mp4")), pid


def test_caption_fit_reports_what_it_cuts():
    cf = export.caption_fit("x", "c" * 300, ["#a"])
    assert cf["truncated"] and cf["cut"] == "text"
    assert len(cf["text"]) <= 280 and cf["text"].endswith("\u2026")
    assert cf["lost"] == len("c" * 300 + "\n\n#a") - len(cf["text"])


def test_caption_fit_keeps_the_caption_and_drops_hashtags_when_it_can():
    cap = "a" * 270
    cf = export.caption_fit("x", cap, ["#one", "#two", "#three"])
    assert cf["cut"] == "tags" and cf["text"].startswith(cap)
    assert cf["dropped_tags"] == ["#two", "#three"]
    assert len(cf["text"]) <= 280


def test_caption_fit_does_not_cut_a_word_in_half():
    cf = export.caption_fit("x", ("word " * 100).strip(), [])
    assert cf["text"].endswith("word\u2026"), cf["text"][-20:]


def test_caption_fit_measures_arabic_the_same_way():
    cf = export.caption_fit("x", "نص عربي طويل " * 40, [])
    assert len(cf["text"]) <= 280 and cf["text"].endswith("\u2026")


def test_spec_checks_name_the_caption_cut_only_where_it_happens(tmp_path):
    p = proj(tmp_path)                       # 300-character caption
    assert "caption" in [c["kind"] for c in export.spec_checks(p, "x", 30)]
    assert not [c for c in export.spec_checks(p, "telegram", 30) if c["kind"] in ("caption", "tags")]


def test_export_pack_spec_records_the_fitted_caption(tmp_path):
    p = proj(tmp_path)
    d = export.export_pack(p, "x", str(tmp_path / "o"), seconds=30)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert spec["caption"]["truncated"] is True and spec["caption"]["limit"] == 280
    assert len(open(os.path.join(d, "caption.txt"), encoding="utf-8").read()) <= 280


# ---------- aspect variants: one project, more than one video
def test_pack_carries_the_variant_rendered_for_the_platform(tmp_path):
    p = proj(tmp_path)                       # 16:9 project
    var = tmp_path / "v.9x16.mp4"; var.write_bytes(b"y")
    p.variants = {"9:16": str(var)}
    d = export.export_pack(p, "tiktok", str(tmp_path / "o"), seconds=20)
    assert open(os.path.join(d, "video.mp4"), "rb").read() == b"y"
    assert json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))["aspect"] == "9:16"


def test_the_aspect_warning_clears_once_the_variant_exists(tmp_path):
    p = proj(tmp_path)
    assert "aspect" in [c["kind"] for c in export.spec_checks(p, "tiktok", 20)]
    var = tmp_path / "v.9x16.mp4"; var.write_bytes(b"y")
    p.variants = {"9:16": str(var)}
    assert "aspect" not in [c["kind"] for c in export.spec_checks(p, "tiktok", 20)]


def test_a_direct_post_uploads_the_variant_when_the_platform_cannot_take_the_native_one(tmp_path, monkeypatch):
    monkeypatch.setenv("GEXO_HOME", str(tmp_path / "h"))
    from gexocreator.core import config; config.HOME = str(tmp_path / "h")
    manager.link("youtube", {"client_id": "a", "client_secret": "b", "refresh_token": "c"})
    var = tmp_path / "v.9x16.mp4"; var.write_bytes(b"y")
    p = proj(tmp_path); p.aspect = "1:1"; p.variants = {"9:16": str(var)}     # YouTube takes 16:9 or 9:16
    seen = {}
    def fake(proj_, creds):
        seen["path"], seen["aspect"] = proj_.video_path, proj_.aspect
        return "https://youtu.be/x"
    monkeypatch.setitem(direct.PUBLISHERS, "youtube", fake)
    assert manager.publish(p, "youtube", str(tmp_path / "o"))["status"] == "posted"
    assert seen == {"path": str(var), "aspect": "9:16"}
    assert p.aspect == "1:1" and p.video_path.endswith("v.mp4"), "the project keeps its own shape"


def test_the_export_pack_says_when_the_video_is_a_stand_in(tmp_path):
    p = proj(tmp_path)
    p.backend = "stand-in"
    d = export.export_pack(p, "x", str(tmp_path / "o"), seconds=30)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert spec["backend"] == "stand-in" and spec["stand_in"] is True
    assert any("stand-in" in w for w in spec["warnings"]), spec["warnings"]


def test_a_real_render_pack_does_not_call_itself_a_stand_in(tmp_path):
    p = proj(tmp_path)
    p.backend = "gemini"
    d = export.export_pack(p, "x", str(tmp_path / "o"), seconds=30)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert spec["backend"] == "gemini" and spec["stand_in"] is False
    assert not any("stand-in" in w for w in spec["warnings"])


# ---------- Bluesky against a stub PDS: real HTTP, real bodies, no monkeypatched transport
def test_bluesky_posts_a_video_over_real_http(tmp_path):
    """A stub that speaks the three XRPC calls Bluesky actually needs, over a socket. The bodies it
    receives are the contract: session login, a video/mp4 blob, then one post record with a video embed."""
    import json, threading, os
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from gexocreator.publish import direct

    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            call = self.path.rsplit("/", 1)[-1]
            seen.append((call, dict(self.headers), body))
            if call == "com.atproto.server.createSession":
                out = {"accessJwt": "jwt-1", "did": "did:plc:abc"}
            elif call == "com.atproto.repo.uploadBlob":
                out = {"blob": {"$type": "blob", "ref": {"$link": "bafkrei"}, "mimeType": "video/mp4", "size": len(body)}}
            else:
                out = {"uri": "at://did:plc:abc/app.bsky.feed.post/3k2", "cid": "bafy"}
            raw = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    p = proj(tmp_path)
    p.aspect = "9:16"
    p.caption_text = "a caption"
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 500)
    p.video_path = str(mp4)
    from gexocreator.publish import http as phttp
    real = phttp.request
    def to_stub(method, url, headers=None, data=None, timeout=300):
        return real(method, url.replace("https://bsky.social/xrpc/", f"http://127.0.0.1:{srv.server_port}/xrpc/"), headers, data, timeout)
    phttp.request = to_stub
    try:
        uri = direct.bluesky(p, {"handle": "me.bsky.social", "app_password": "app-pass"})
    finally:
        phttp.request = real
        srv.shutdown()
    assert uri == "at://did:plc:abc/app.bsky.feed.post/3k2"
    assert [c[0] for c in seen] == ["com.atproto.server.createSession", "com.atproto.repo.uploadBlob",
                                    "com.atproto.repo.createRecord"]
    login = json.loads(seen[0][2])
    assert login == {"identifier": "me.bsky.social", "password": "app-pass"}
    assert seen[1][1]["Content-Type"] == "video/mp4" and seen[1][2] == mp4.read_bytes()
    rec = json.loads(seen[2][2])
    assert rec["repo"] == "did:plc:abc" and rec["collection"] == "app.bsky.feed.post"
    assert rec["record"]["$type"] == "app.bsky.feed.post"
    embed = rec["record"]["embed"]
    assert embed["$type"] == "app.bsky.embed.video"
    assert embed["video"]["ref"]["$link"] == "bafkrei"
    assert embed["aspectRatio"] == {"width": 9, "height": 16}
    assert seen[2][1]["Authorization"] == "Bearer jwt-1"


def test_bluesky_refuses_what_it_cannot_accept_before_logging_in(tmp_path):
    from gexocreator.publish import direct
    from gexocreator.publish.http import HttpError
    import pytest
    from gexocreator.core.project import Scene
    p = proj(tmp_path)
    p.scenes = [Scene(title=f"s{i}", narration="n", duration=100.0) for i in range(4)]   # 400 s
    with pytest.raises(HttpError) as e:
        direct.bluesky(p, {"handle": "h", "app_password": "x"})
    assert "180s" in str(e.value), "a 400 second video must be refused before any upload"
