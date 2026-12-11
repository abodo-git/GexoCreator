"""A pack for a project whose video is gone has to say the video is gone.

export_pack copies the video only when the file exists, and writes caption.txt and spec.json either way. So a
project whose video was deleted, moved or never rendered produces a folder that looks like a pack - the
folder exists, the caption and the spec are in it - with nothing to post, and publish() reports "exported".
The user is reminded to post it by hand, opens the folder, and there is no video in it.

Measured 2026-12-11 on the real path (manager.publish for an unlinked platform): status "exported", the pack
folder returned, no warning anywhere about the missing file.
"""
import os

from gexocreator.core import config
from gexocreator.core.project import Project
from gexocreator.publish import manager


def _project(tmp_path, with_video):
    config.HOME = str(tmp_path / "h")
    v = tmp_path / "v.mp4"
    if with_video:
        v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption")


def test_a_pack_with_no_video_says_so(tmp_path):
    p = _project(tmp_path, with_video=False)
    r = manager.publish(p, "telegram", str(tmp_path / "out"))
    assert r["status"] == "exported", r
    said = [c for c in r.get("checks") or [] if c.get("kind") == "video"]
    assert said, (f"the pack has no video.mp4 and nothing in the result says so: checks={r.get('checks')}")


def test_a_pack_with_its_video_says_nothing_about_a_missing_one(tmp_path):
    """The guard has to stay silent on the normal path, or it is noise nobody reads."""
    p = _project(tmp_path, with_video=True)
    r = manager.publish(p, "telegram", str(tmp_path / "out"))
    assert r["status"] == "exported", r
    assert not [c for c in r.get("checks") or [] if c.get("kind") == "video"], r.get("checks")
    assert os.path.exists(os.path.join(str(tmp_path / "out"), "telegram", "video.mp4"))


def test_the_app_can_say_the_video_is_missing_in_both_languages():
    """A check the screen cannot render is a check the user never sees: the export line maps each check kind
    to a translated warning, and an unmapped kind would fall through to the length wording and raise."""
    from gexocreator.core.i18n import STRINGS
    for lang in ("en", "ar"):
        text = STRINGS[lang].get("warn_video")
        assert text, f"no warn_video in {lang}"
        assert "{" not in text, f"warn_video in {lang} takes a placeholder the check does not carry: {text}"


def test_the_export_line_says_the_video_is_missing(tmp_path):
    """The real screen path: manager.publish, then the same mapping the Schedule handler uses."""
    from gexocreator.core.i18n import STRINGS
    p = _project(tmp_path, with_video=False)
    r = manager.publish(p, "telegram", str(tmp_path / "out"))
    warn_key = {"aspect": "warn_aspect", "length": "warn_length",
                "caption": "warn_caption", "tags": "warn_tags", "video": "warn_video"}
    said = []
    for c in r.get("checks") or []:
        k = warn_key.get(c["kind"], "warn_length")
        said.append(STRINGS["en"][k].format(platform="Telegram", **{x: c[x] for x in c if x != "kind"}))
    assert any("missing" in s for s in said), said
