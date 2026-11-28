"""Direct publishers. Each takes (project, creds) and returns the post URL or id."""
from __future__ import annotations
import json, urllib.parse
from . import http
from .export import fit_caption


def _text(project, pid):
    return fit_caption(pid, project.caption_text or project.title, project.hashtags)


def telegram(project, creds):
    url = f"https://api.telegram.org/bot{creds['bot_token']}/sendVideo"
    body, h = http.multipart({"chat_id": creds["chat_id"], "caption": _text(project, "telegram"), "supports_streaming": "true"},
                             "video", project.video_path)
    _, r = http.request("POST", url, h, body)
    if not r.get("ok"):
        raise http.HttpError(str(r)[:200])
    return f"telegram:{r['result']['message_id']}"


def mastodon(project, creds):
    base = creds["instance_url"].rstrip("/")
    auth = {"Authorization": f"Bearer {creds['access_token']}"}
    body, h = http.multipart({"description": project.title}, "file", project.video_path)
    _, m = http.request("POST", f"{base}/api/v2/media", {**auth, **h}, body)
    data = urllib.parse.urlencode({"status": _text(project, "mastodon"), "media_ids[]": m["id"], "visibility": "public"}).encode()
    _, s = http.request("POST", f"{base}/api/v1/statuses", {**auth, "Content-Type": "application/x-www-form-urlencoded"}, data)
    return s.get("url") or s.get("id")


def wordpress(project, creds):
    import base64
    base = creds["site_url"].rstrip("/")
    tok = base64.b64encode(f"{creds['username']}:{creds['app_password']}".encode()).decode()
    auth = {"Authorization": f"Basic {tok}"}
    body, h = http.multipart({"title": project.title}, "file", project.video_path)
    _, m = http.request("POST", f"{base}/wp-json/wp/v2/media", {**auth, **h}, body)
    content = f'<!-- wp:video --><figure class="wp-block-video"><video controls src="{m["source_url"]}"></video></figure><!-- /wp:video --><p>{_text(project, "wordpress")}</p>'
    payload = json.dumps({"title": project.title, "content": content, "status": "publish"}).encode()
    _, p = http.request("POST", f"{base}/wp-json/wp/v2/posts", {**auth, "Content-Type": "application/json"}, payload)
    return p.get("link")


PUBLISHERS = {"telegram": telegram, "mastodon": mastodon, "wordpress": wordpress}
