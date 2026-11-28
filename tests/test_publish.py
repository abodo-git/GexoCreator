import datetime, os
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
    assert r["status"] == "exported" and "500" in r["error"]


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
