"""A pack has to carry both numbers: how long the video is, and the limit it was checked against.

The pack is what he posts by hand a week later, on a platform whose limits he reads at the time. Today
spec.json records the platform, the aspect, the backend and the caption counts, but not one word about
length: the check ran (the warning names both numbers when the video is over the limit) and then the numbers
were dropped. A pack that is over the limit and a pack that was never measured read the same, so he cannot
tell from the folder whether the 200s video is fine on this platform or was refused by it.

The pair, not the single number: a duration alone means nothing without the limit it was measured against,
and a limit alone says nothing about this video.
"""
import json
import os

from gexocreator.core.project import Project
from gexocreator.publish import export
from gexocreator.publish.platforms import PLATFORMS


def _project(tmp_path):
    v = tmp_path / "v.mp4"; v.write_bytes(b"x")
    return Project(title="T", video_path=str(v), caption_text="a caption")


def test_the_pack_records_the_duration_and_the_limit_it_was_checked_against(tmp_path):
    p = _project(tmp_path)
    over = float(PLATFORMS["tiktok"].max_seconds + 60)
    d = export.export_pack(p, "tiktok", str(tmp_path / "out"), seconds=over)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert spec["length"]["seconds"] == over, spec
    assert spec["length"]["limit_seconds"] == PLATFORMS["tiktok"].max_seconds, spec
    assert spec["length"]["checked"] is True and spec["length"]["over_limit"] is True, spec


def test_a_pack_whose_length_was_never_measured_does_not_read_as_fine(tmp_path):
    """seconds=0 is what the pack gets when the file could not be measured. A zero that reads as a
    measurement is the lie: "0s, limit 140s" looks like a video that fits."""
    p = _project(tmp_path)
    d = export.export_pack(p, "tiktok", str(tmp_path / "out"), seconds=0.0)
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert spec["length"]["checked"] is False, spec
    assert spec["length"]["seconds"] is None, spec
    assert spec["length"]["limit_seconds"] == PLATFORMS["tiktok"].max_seconds, spec
