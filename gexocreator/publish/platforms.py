"""Platform registry. mode: 'direct' = we can post through an official API once linked,
'export' = export pack + reminder only. Limits are conservative published values."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Platform:
    id: str
    name: str
    mode: str                 # direct | export
    max_caption: int
    max_seconds: int
    aspects: tuple
    fields: tuple = ()        # credential field names needed to link (stored in secret store)
    note: str = ""


PLATFORMS = {p.id: p for p in [
    Platform("telegram", "Telegram channel", "direct", 1024, 3600, ("16:9", "9:16", "1:1"), ("bot_token", "chat_id"), "Bot must be channel admin."),
    Platform("mastodon", "Mastodon", "direct", 500, 300, ("16:9", "9:16", "1:1"), ("instance_url", "access_token")),
    Platform("wordpress", "WordPress", "direct", 100000, 3600, ("16:9", "9:16", "1:1"), ("site_url", "username", "app_password"), "Uses an application password."),
    Platform("youtube", "YouTube", "direct", 5000, 43200, ("16:9", "9:16"), ("client_id", "client_secret", "refresh_token"), "Needs a Google Cloud OAuth client (YouTube Data API v3). Unverified apps upload as private."),
    Platform("facebook", "Facebook Page", "direct", 63206, 14400, ("16:9", "9:16", "1:1", "4:5"), ("page_id", "page_token"), "Long-lived Page token with pages_manage_posts."),
    Platform("instagram", "Instagram", "export", 2200, 900, ("9:16", "1:1", "4:5"), (), "Business account + Graph API review."),
    Platform("tiktok", "TikTok", "export", 2200, 600, ("9:16",), (), "Content Posting API needs approval."),
    Platform("x", "X", "export", 280, 140, ("16:9", "9:16", "1:1", "4:5"), (), "Paid API tier."),
    Platform("linkedin", "LinkedIn", "export", 3000, 600, ("16:9", "1:1", "9:16", "4:5"), (), "Needs Marketing/Share partner access."),
    Platform("bluesky", "Bluesky", "direct", 300, 180, ("16:9", "9:16", "1:1"), ("handle", "app_password"), "Use an app password (Settings > Privacy and security). Video max 3 min, 50 MB."),
    Platform("pinterest", "Pinterest", "export", 500, 300, ("9:16", "1:1", "4:5"), ()),
    Platform("threads", "Threads", "export", 500, 300, ("9:16", "1:1", "16:9", "4:5"), ()),
    Platform("snapchat", "Snapchat", "export", 250, 60, ("9:16",), ()),
]}
