"""Every file a project writes is named from its title, and the id stays the internal key."""
import json
import os

from gexocreator.core import naming
from gexocreator.core.project import Project


def test_a_title_becomes_a_file_name_in_any_script():
    assert naming.slug("ثلاث نصائح للنوم العميق") == "ثلاث-نصائح-للنوم-العميق"
    assert naming.slug("5 tips: better sleep?") == "5-tips-better-sleep"
    assert naming.slug("  spaced   out  ") == "spaced-out"
    assert naming.slug("") == "video"
    assert naming.slug("///") == "video"


def test_every_file_of_a_project_shares_one_stem(tmp_path):
    p = Project(id="ab12cd34", title="نوم عميق", aspect="16:9")
    stem = naming.stem(p, str(tmp_path))
    assert os.path.basename(naming.project_file(p, str(tmp_path))) == f"{stem}.json"
    assert os.path.basename(naming.video_file(p, str(tmp_path))) == f"{stem}.mp4"
    assert os.path.basename(naming.video_file(p, str(tmp_path), "9:16")) == f"{stem}.9x16.mp4"
    assert os.path.basename(naming.scene_audio(p, str(tmp_path), 3)) == f"{stem}_scene3.wav"
    assert os.path.basename(naming.export_dir(p, str(tmp_path))) == f"{stem}_export"
    assert stem == "نوم-عميق", "the id is not in the name unless it has to be"


def test_two_projects_with_one_title_do_not_overwrite_each_other(tmp_path):
    a = Project(id="aaaa1111", title="Sleep tips")
    b = Project(id="bbbb2222", title="Sleep tips")
    naming.save_project(a, str(tmp_path))
    naming.save_project(b, str(tmp_path))
    assert naming.stem(a, str(tmp_path)) == "Sleep-tips"
    assert naming.stem(b, str(tmp_path)) == "Sleep-tips-bbbb2222"
    assert naming.stem(b, str(tmp_path)) == "Sleep-tips-bbbb2222", "and it stays the same on the next call"
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_saving_under_the_title_removes_the_old_id_named_file(tmp_path):
    p = Project(id="cafe0001", title="Old name")
    legacy = tmp_path / "cafe0001.json"
    legacy.write_text(json.dumps({"id": "cafe0001"}), encoding="utf-8")
    path = naming.save_project(p, str(tmp_path))
    assert path.endswith("Old-name.json") and os.path.exists(path)
    assert not legacy.exists(), "one project, one row in the list"
