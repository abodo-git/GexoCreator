"""Deleting a project says what it actually removed.

On Windows a file that is open cannot be deleted: the rendered video may be playing, or the render
host may still hold a scene's wav. delete_project swallowed every error, so the screen said "Project
deleted" whether or not it was. The row could come back on the next refresh with no explanation, or a
video stayed on disk with nothing to say so.

The delete now reports the files it removed and the ones it could not, and the screen can tell whether
the project is really gone.
"""
import os

from gexocreator.core.project import Project, Scene
from gexocreator.core import naming
from gexocreator.ui import app as ui


def _project(folder, title="Sleep tips"):
    p = Project(title=title, scenes=[Scene(title="Start small", narration="one two three")])
    p.save(os.path.join(folder, naming.project_file(p, folder)))
    with open(naming.video_file(p, folder), "wb") as f:
        f.write(b"not really a video")
    return p


def _locked(paths):
    """An os.remove that refuses the given paths the way Windows does when a file is open."""
    real = os.remove
    blocked = {os.path.abspath(x) for x in paths}

    def remove(path, *a, **k):
        if os.path.abspath(path) in blocked:
            raise PermissionError(13, "The process cannot access the file", str(path))
        return real(path, *a, **k)

    return remove


def test_a_file_that_cannot_be_removed_is_reported_not_swallowed(tmp_path, monkeypatch):
    folder = str(tmp_path)
    p = _project(folder)
    video = naming.video_file(p, folder)
    monkeypatch.setattr(ui.os, "remove", _locked([video]))
    removed, failed = ui.delete_project(p, folder)
    assert [os.path.basename(x) for x in removed] == [os.path.basename(naming.project_file(p, folder))]
    assert [os.path.basename(x) for x, _ in failed] == [os.path.basename(video)]
    assert "cannot access" in str(failed[0][1]).lower()


def test_a_project_whose_own_file_survives_is_still_on_disk(tmp_path, monkeypatch):
    folder = str(tmp_path)
    p = _project(folder)
    monkeypatch.setattr(ui.os, "remove", _locked([naming.project_file(p, folder)]))
    ui.delete_project(p, folder)
    assert ui.project_still_on_disk(p, folder) is True, (
        "the project's own file is still there, so the screen must not say the project is gone")


def test_a_project_that_was_removed_is_gone(tmp_path):
    folder = str(tmp_path)
    p = _project(folder)
    _removed, failed = ui.delete_project(p, folder)
    assert failed == []
    assert ui.project_still_on_disk(p, folder) is False


def test_a_locked_file_leaves_the_project_in_the_list(tmp_path, monkeypatch):
    """The precondition the message depends on: the file really does survive, so the row really does
    come back. This one holds on the old build too; it is here so the failure mode stays documented."""
    folder = str(tmp_path)
    p = _project(folder)
    monkeypatch.setattr(ui, "OUT", folder)
    monkeypatch.setattr(ui.os, "remove", _locked([naming.project_file(p, folder)]))
    ui.delete_project(p, folder)
    projects, _bad = ui.list_projects_with_errors()
    assert [x.id for x in projects] == [p.id]


def test_the_message_says_what_happened_in_both_languages():
    """The two sentences the screen shows when a delete did not finish."""
    from gexocreator.core.i18n import t
    assert t("en", "delete_failed") == (
        "The project could not be deleted: a file is still open. Close it and try again.")
    assert t("en", "deleted_partly").format(n=2) == (
        "Project deleted, but 2 of its files could not be removed.")
    assert t("ar", "deleted_partly").format(n=2) != t("en", "deleted_partly").format(n=2)
