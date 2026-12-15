"""A pack that is missing a part has to name the part.

export_pack copies the cover only when the file is on disk, and until now wrote nothing when it was not: the
folder has video.mp4, caption.txt and spec.json, the spec's warnings say nothing about the cover, and the pack
looks complete. A missing video at least says so ("this pack has nothing to post"); a missing cover is worse
than that, because the pack it leaves behind reads as finished and he finds out on the platform, where a post
goes out with whatever thumbnail the platform invents.

Parent, 2026-12-15 06:02: "الحزمة الناقصة تقول أي جزء نقص، لا أن تنقص وحدها. وغطاء غائب بلا كلمة أسوأ من
فيديو غائب بكلمة، لأن الأول يبدو مكتملًا."
"""
import json
import os

from gexocreator.core.project import Project
from gexocreator.publish import export


def _project_without_cover(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption")


def test_a_pack_with_no_cover_names_the_cover(tmp_path):
    p = _project_without_cover(tmp_path)
    d = export.export_pack(p, "tiktok", str(tmp_path / "out"))
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert not os.path.exists(os.path.join(d, "cover.png"))
    said = " ".join(spec["warnings"])
    assert "cover" in said.lower(), said


def test_the_checks_carry_the_missing_cover_so_the_record_can_say_it(tmp_path):
    """spec.json is the pack's own account; the checks are what travels back to the app's record, and a pack
    that is incomplete has to say which part on both, or the screen and the folder disagree."""
    p = _project_without_cover(tmp_path)
    checks = export.spec_checks(p, "tiktok", 0.0, pack=True)
    kinds = [c["kind"] for c in checks]
    assert "cover" in kinds, checks
    assert "video" not in kinds, checks


def test_a_pack_with_a_cover_says_nothing_about_one(tmp_path):
    p = _project_without_cover(tmp_path)
    from gexocreator.video.cover import cover_path
    open(cover_path(p.video_path), "wb").write(b"x")
    checks = export.spec_checks(p, "tiktok", 0.0, pack=True)
    assert "cover" not in [c["kind"] for c in checks], checks


def test_a_post_does_not_report_a_cover_it_was_never_going_to_send(tmp_path):
    """publish/direct.py never reads cover.png, so a missing cover is not a fact about the post. Reporting it
    there put a warning on every ordinary post - the units gate caught exactly that on two fixtures."""
    p = _project_without_cover(tmp_path)
    assert "cover" not in [c["kind"] for c in export.spec_checks(p, "tiktok", 0.0)], "the post reported a cover"
