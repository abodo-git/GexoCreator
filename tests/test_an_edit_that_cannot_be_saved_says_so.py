"""An edit that could not be saved must not say Done.

Every edit handler in the edit view ends the same way: persist(); render(); snack(L("done")). persist() calls
naming.save_project() with nothing catching a write failure, so a read-only home or a full disk raises out of the
click handler - no confirmation, no error, and the project file on disk still holds the old text while the
screen's copy holds the new one. He closes the app and the edit is gone, having never been told it was not saved.
"""
from tests.test_ui import button, click, go, make_project, page, snack_text  # noqa: F401
from gexocreator.core import naming


def test_a_scene_edit_that_cannot_be_saved_says_so(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 4)                                  # the edit view

    def boom(_p, _out=None):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(naming, "save_project", boom)

    click(page, button(page, "Add scene"))       # must not raise out of the handler

    said = snack_text(page)
    assert "Done" != said.strip(), f"the app said Done while nothing was saved: {said!r}"
    assert "could not be saved" in said.lower(), said


def test_the_sentence_says_the_edit_was_not_saved():
    from gexocreator.core.i18n import t
    assert t("en", "edit_not_saved") == ("the project could not be saved, so this change is not on disk")
    assert t("ar", "edit_not_saved") == ("تعذّر حفظ المشروع، فهذا التغيير ليس على القرص")
