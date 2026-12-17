"""Direct publishers. Each takes (project, creds) and returns the post URL or id."""
from __future__ import annotations
import json, urllib.parse
from . import http
from .export import fit_caption


def _named(answer, what):
    """The name the platform gave the thing it just made, or a raise that says it gave none.

    A call that comes back 200 with no post in it is not a post: the app cannot tell whether it landed, so it
    must not say "posted" - the row would claim a public post and no pack would be made for him to post by
    hand. Raising here reaches the same "uncertain" the rest of the publishers get."""
    if isinstance(answer, dict):
        for key in ("url", "link", "id", "uri"):
            if answer.get(key):
                return answer[key]
    raise http.HttpError(f"{what} answered and named no post")


def _text(project, pid):
    return fit_caption(pid, project.caption_text or project.title, project.hashtags)


def telegram(project, creds):
    url = f"https://api.telegram.org/bot{creds['bot_token']}/sendVideo"
    body, h = http.multipart({"chat_id": creds["chat_id"], "caption": _text(project, "telegram"), "supports_streaming": "true"},
                             "video", project.video_path)
    _, r = http.request("POST", url, h, body)
    if not r.get("ok"):
        # the API answered and refused: nothing was posted
        raise http.PlatformRefused(str(r)[:200])
    return f"telegram:{r['result']['message_id']}"


def mastodon(project, creds):
    base = creds["instance_url"].rstrip("/")
    auth = {"Authorization": f"Bearer {creds['access_token']}"}
    body, h = http.multipart({"description": project.title}, "file", project.video_path)
    _, m = http.request("POST", f"{base}/api/v2/media", {**auth, **h}, body)
    if not m.get("id"):
        raise http.HttpError("mastodon's upload answered and named no media")
    data = urllib.parse.urlencode({"status": _text(project, "mastodon"), "media_ids[]": m["id"], "visibility": "public"}).encode()
    _, s = http.request("POST", f"{base}/api/v1/statuses", {**auth, "Content-Type": "application/x-www-form-urlencoded"}, data)
    return _named(s, "mastodon")


def wordpress(project, creds):
    import base64
    base = creds["site_url"].rstrip("/")
    tok = base64.b64encode(f"{creds['username']}:{creds['app_password']}".encode()).decode()
    auth = {"Authorization": f"Basic {tok}"}
    body, h = http.multipart({"title": project.title}, "file", project.video_path)
    _, m = http.request("POST", f"{base}/wp-json/wp/v2/media", {**auth, **h}, body)
    if not m.get("source_url"):
        raise http.HttpError("wordpress's upload answered and named no file")
    content = f'<!-- wp:video --><figure class="wp-block-video"><video controls src="{m["source_url"]}"></video></figure><!-- /wp:video --><p>{_text(project, "wordpress")}</p>'
    payload = json.dumps({"title": project.title, "content": content, "status": "publish"}).encode()
    _, p = http.request("POST", f"{base}/wp-json/wp/v2/posts", {**auth, "Content-Type": "application/json"}, payload)
    return _named(p, "wordpress")


def youtube(project, creds):
    import urllib.parse as up
    _, tok = http.request("POST", "https://oauth2.googleapis.com/token", {"Content-Type": "application/x-www-form-urlencoded"},
                          up.urlencode({"client_id": creds["client_id"], "client_secret": creds["client_secret"],
                                        "refresh_token": creds["refresh_token"], "grant_type": "refresh_token"}).encode())
    auth = {"Authorization": f"Bearer {tok['access_token']}"}
    meta = {"snippet": {"title": project.title[:100], "description": _text(project, "youtube"),
                        "tags": [h.lstrip("#") for h in project.hashtags][:15]},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}
    size = __import__("os").path.getsize(project.video_path)
    init = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
    _, loc = http.request_with_headers("POST", init, {**auth, "Content-Type": "application/json; charset=UTF-8",
                                       "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"}, json.dumps(meta).encode())
    with open(project.video_path, "rb") as f:
        _, v = http.request("PUT", loc, {"Content-Type": "video/mp4"}, f.read())
    return f"https://youtu.be/{_named(v, 'youtube')}"


def facebook(project, creds):
    body, h = http.multipart({"access_token": creds["page_token"], "description": _text(project, "facebook"), "title": project.title},
                             "source", project.video_path)
    _, r = http.request("POST", f"https://graph-video.facebook.com/v19.0/{creds['page_id']}/videos", h, body)
    return f"facebook:{_named(r, 'facebook')}"


def bluesky(project, creds):
    import datetime, os
    pds = "https://bsky.social/xrpc/"
    jh = {"Content-Type": "application/json"}
    # Bluesky's limits, checked before the login: no point opening a session to upload something it
    # will refuse, and the message says which limit and by how much.
    size = os.path.getsize(project.video_path)
    if size > 50 * 1024 * 1024:
        raise http.HttpError(f"video is {size / 1048576:.1f} MB, Bluesky allows 50 MB")
    seconds = sum(getattr(s, "duration", 0) or 0 for s in project.scenes)
    if seconds > 180:
        raise http.HttpError(f"video is {int(round(seconds))}s, Bluesky allows 180s")
    _, sess = http.request("POST", pds + "com.atproto.server.createSession", jh,
                           json.dumps({"identifier": creds["handle"], "password": creds["app_password"]}).encode())
    auth = {"Authorization": f"Bearer {sess['accessJwt']}"}
    with open(project.video_path, "rb") as f:
        _, up = http.request("POST", pds + "com.atproto.repo.uploadBlob", {**auth, "Content-Type": "video/mp4"}, f.read())
    W, H = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "2:3": (2, 3)}.get(project.aspect, (16, 9))
    rec = {"$type": "app.bsky.feed.post", "text": _text(project, "bluesky"),
           "createdAt": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "embed": {"$type": "app.bsky.embed.video", "video": up["blob"], "alt": project.title,
                     "aspectRatio": {"width": W, "height": H}}}
    _, r = http.request("POST", pds + "com.atproto.repo.createRecord", {**auth, **jh},
                        json.dumps({"repo": sess["did"], "collection": "app.bsky.feed.post", "record": rec}).encode())
    return _named(r, "bluesky")


def verify_telegram(creds):
    """Ask Telegram who this bot is. The cheapest authenticated call it has."""
    _, r = http.request("GET", f"https://api.telegram.org/bot{creds['bot_token']}/getMe", timeout=6)
    return bool(r.get("ok"))


def verify_mastodon(creds):
    """Ask the instance whose account this token belongs to."""
    base = creds["instance_url"].rstrip("/")
    _, r = http.request("GET", f"{base}/api/v1/accounts/verify_credentials",
                        {"Authorization": f"Bearer {creds['access_token']}"}, timeout=6)
    return bool(r.get("id") or r.get("username"))


# Platforms with a cheap authenticated call that answers "is this token mine?". The rest are deliberately
# absent: youtube and facebook need an OAuth dance that is not a check, and bluesky needs a session made with
# the app password first. A platform that is not here is not guessed at - the app says it has not verified
# the token and claims nothing (parent's rule, 2026-12-14).
VERIFIERS = {"telegram": verify_telegram, "mastodon": verify_mastodon}

PUBLISHERS = {"bluesky": bluesky, "youtube": youtube, "facebook": facebook, "telegram": telegram, "mastodon": mastodon, "wordpress": wordpress}
