"""A deliverable that dies part-way must not be left at its own name.

The video was the first instance of this class: a killed render left a valid-looking eleven-second mp4
under the finished video's name, and ffprobe opened it happily. The video is not the only file the app
hands a person. The project JSON is the whole script, the scene wav is the voice, the export pack is
what gets uploaded, the cover is what a platform shows before the video plays, and the settings and the
publish queue are what the app promised to do later. Each of those was written straight through to its
own name, so each of them could be a corpse with the right file name on it.

Every test here kills a write after some bytes have landed and then asks the folder the question the
user would ask: is the file that is there the file that was promised? The failure messages carry the
size that was actually left, so a red says how much of the file the user would have opened.
"""
import json
import os

import pytest

from gexocreator.core import config, naming, pipeline
from gexocreator.core import project as project_mod
from gexocreator.core.project import Project, Scene
from gexocreator.publish import export as export_mod
from gexocreator.publish import scheduler
from gexocreator.video import cover as cover_mod


def _half_written(path, message):
    """What a process killed mid-write leaves at the path it was writing."""
    return f"{message}: {os.path.getsize(path)} bytes of it are still at {path}"


def test_a_project_save_that_dies_part_way_leaves_the_old_project_readable(tmp_path, monkeypatch):
    p = Project(title="Before", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    f = str(tmp_path / "p.json")
    p.save(f)
    good = os.path.getsize(f)

    def dies(obj, fp, **kw):
        fp.write('{"id": "half')          # the kill lands here, mid-JSON
        fp.flush()
        raise OSError("killed while saving the project")

    monkeypatch.setattr(project_mod.json, "dump", dies)
    p.title = "After"
    with pytest.raises(OSError):
        p.save(f)

    try:
        loaded = Project.load(f)
    except ValueError:
        raise AssertionError(_half_written(f, "the project file no longer parses as JSON") +
                             f"; the good save was {good} bytes")
    assert loaded.title == "Before", (
        f"a save that died replaced a {good}-byte project with the half-written one: "
        f"title is now {loaded.title!r}")


def test_settings_and_the_publish_queue_survive_a_write_that_dies_part_way(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", str(tmp_path / "h"))
    config.save_settings({"ui_lang": "ar", "text_model": "m"})
    scheduler._save([{"id": "a", "status": "pending"}])

    def dies(obj, fp, **kw):
        fp.write('{"ui_lan')
        fp.flush()
        raise OSError("killed while writing settings")

    monkeypatch.setattr(project_mod.json, "dump", dies)
    with pytest.raises(OSError):
        config.save_settings({"ui_lang": "en", "text_model": "other"})
    with pytest.raises(OSError):
        scheduler._save([{"id": "b", "status": "pending"}])

    s = config.load_settings()
    assert s.get("ui_lang") == "ar", f"settings.json was replaced by a half-written file: {s}"
    q = scheduler.load()
    assert [i["id"] for i in q] == ["a"], f"schedule.json lost a promised post to a half write: {q}"


class _DiesVoicing:
    """A voice backend that writes the head of a wav and then dies, which is what a kill looks like."""

    last_usage = {}

    def tts(self, text, voice, out):
        with open(out, "wb") as f:
            f.write(b"RIFF" + b"\x00" * 400)
            f.flush()
        raise RuntimeError("killed while voicing line 1")


def test_a_voice_line_that_dies_part_way_leaves_nothing_at_the_scene_path(tmp_path):
    p = Project(idea="x", lang="en")
    p.title = "Atomic Voice"
    p.scenes = [Scene(title="S1", narration="One line.")]
    with pytest.raises(RuntimeError):
        pipeline._voice_lines(p, _DiesVoicing(), str(tmp_path), "", None, None, "gemini")
    out = naming.scene_audio(p, str(tmp_path), 0)
    assert not os.path.exists(out), _half_written(out, "a half-written voice file was left at the scene path")


def _export_project(tmp_path):
    vid = tmp_path / "Atomic-Export.mp4"
    vid.write_bytes(b"\x00" * 200_000)
    p = Project(title="Atomic Export", video_path=str(vid))
    p.scenes = [Scene(title="S1", narration="One line.")]
    return p


def test_an_export_pack_that_dies_while_copying_the_video_leaves_no_video_in_the_pack(tmp_path, monkeypatch):
    p = _export_project(tmp_path)

    def dies(src, dst, **kw):
        with open(dst, "wb") as f:
            f.write(b"\x00" * 4096)
            f.flush()
        raise OSError("killed while copying the video into the pack")

    monkeypatch.setattr(export_mod.shutil, "copy2", dies)
    out_dir = str(tmp_path / "out")
    with pytest.raises(OSError):
        export_mod.export_pack(p, "youtube", out_dir)
    pack = os.path.join(out_dir, "youtube", "video.mp4")
    assert not os.path.exists(pack), _half_written(pack, "a quarter of the video was left in the export pack")


def test_an_export_pack_that_dies_while_writing_the_spec_leaves_no_half_json(tmp_path, monkeypatch):
    p = _export_project(tmp_path)
    out_dir = str(tmp_path / "out")

    def dies(obj, fp, **kw):
        fp.write('{"platform": "YouTu')
        fp.flush()
        raise OSError("killed while writing the spec")

    monkeypatch.setattr(export_mod.json, "dump", dies)
    with pytest.raises(OSError):
        export_mod.export_pack(p, "youtube", out_dir)
    spec = os.path.join(out_dir, "youtube", "spec.json")
    if os.path.exists(spec):
        try:
            json.load(open(spec, encoding="utf-8"))
        except ValueError:
            raise AssertionError(_half_written(spec, "the spec in the export pack does not parse"))


def test_a_cover_that_dies_part_way_leaves_nothing_at_the_cover_path(tmp_path, monkeypatch):
    p = Project(title="Atomic Cover", idea="x", lang="en")
    p.scenes = [Scene(title="S1", narration="One line.")]
    out = cover_mod.cover_path(str(tmp_path / "Atomic-Cover.mp4"))

    def dies(self, fp, *a, **kw):
        with open(fp, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")          # the signature and nothing behind it
            f.flush()
        raise OSError("killed while writing the cover")

    monkeypatch.setattr(cover_mod.Image.Image, "save", dies)
    with pytest.raises(OSError):
        cover_mod.render_cover(p, out)
    assert not os.path.exists(out), _half_written(out, "a cover with no picture in it was left at the cover path")


# A kill cannot run a cleanup handler, so the part file survives it. The deliverable name is honest and the
# user's folder is not: a real 786,480-byte "…Calmer-Mornings.part.mp4" sat beside the project after a killed
# render, and every killed save left a ".{name}.{pid}.part.json" that nothing ever removed. A part file is
# garbage the moment the process that owns it is gone, and the next write to that target is the moment to say so.

def _dead_pid():
    import subprocess, sys
    c = subprocess.Popen([sys.executable, "-c", "pass"])
    c.wait()
    return c.pid


def test_a_part_left_by_a_killed_save_is_removed_by_the_next_save(tmp_path):
    p = Project(title="Swept", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    f = str(tmp_path / "Swept.json")
    orphan = str(tmp_path / f".Swept.{_dead_pid()}.part.json")
    with open(orphan, "wb") as fh:
        fh.write(b'{"id": "half')
    p.save(f)
    assert not os.path.exists(orphan), f"a part file left by a killed save is still there: {orphan}"
    assert os.path.exists(f)


def test_a_part_left_by_a_killed_render_is_swept_when_anything_is_saved_in_that_folder(tmp_path):
    from gexocreator.core import naming
    p = Project(title="Swept Folder", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    orphan = str(tmp_path / f".Swept-Folder.{_dead_pid()}.part.mp4")
    with open(orphan, "wb") as fh:
        fh.write(b"\x00" * 4096)
    naming.save_project(p, str(tmp_path))
    assert not os.path.exists(orphan), (
        f"a part file left by a killed render is still in the project folder: {orphan}")


def test_a_part_being_written_by_a_live_process_is_left_alone(tmp_path):
    import subprocess, sys
    p = Project(title="Live", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    f = str(tmp_path / "Live.json")
    live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        mine = str(tmp_path / f".Live.{live.pid}.part.json")
        with open(mine, "wb") as fh:
            fh.write(b"in flight")
        p.save(f)
        assert os.path.exists(mine), f"a part file belonging to the live writer {live.pid} was deleted"
    finally:
        live.kill(); live.wait()


def test_a_part_with_a_second_extension_is_swept_too(tmp_path):
    """The renderer mixes its audio beside the part video, so a killed render leaves a name like
    ".Foo.1234.part.mp4.audio.wav" - 2.2 MB of wav next to the 786 KB of video. A sweep that only knows
    about one extension after ".part" clears the video and leaves the wav behind, which is half a cleanup."""
    from gexocreator.core import naming
    p = Project(title="Swept Audio", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    orphan = str(tmp_path / f".Swept-Audio.{_dead_pid()}.part.mp4.audio.wav")
    with open(orphan, "wb") as fh:
        fh.write(b"\x00" * 4096)
    naming.save_project(p, str(tmp_path))
    assert not os.path.exists(orphan), f"a part file with a compound extension was left behind: {orphan}"


def test_a_part_left_by_a_killed_writer_is_swept_even_before_it_is_reaped(tmp_path):
    """A killed child is a zombie until someone waits on it, and a zombie still answers signal 0.

    It can never write another byte, so its part file is garbage the moment it is killed - but a liveness
    check that only asks "does signal 0 reach this pid" says alive and keeps the file. Measured here: after
    kill -9 of a writer, ps said state Z and os.kill(pid, 0) said alive, and the 1024-byte part it left
    survived the sweep.
    """
    import subprocess, sys, time
    p = Project(title="Zombie", idea="x")
    p.scenes = [Scene(title="S1", narration="one line")]
    f = str(tmp_path / "Zombie.json")
    z = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        orphan = str(tmp_path / f".Zombie.{z.pid}.part.json")
        with open(orphan, "wb") as fh:
            fh.write(b"in flight")
        z.kill()
        time.sleep(0.3)                      # the kill is delivered, nothing has waited on it
        p.save(f)
        assert not os.path.exists(orphan), (
            f"a part file left by a killed, unreaped writer is still there: {orphan}")
    finally:
        z.wait()
