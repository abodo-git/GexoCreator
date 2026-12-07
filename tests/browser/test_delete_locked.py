"""A delete that cannot finish says so, in the sentence the user reads.

The delete reports what it removed and what it could not, but the report is not what a person sees. The
join between them is the screen: when a file is still open the app must pick "could not be deleted" and
not "deleted". This drives the real screen, makes the projects folder refuse the removal the way Windows
refuses an open file, and reads the sentence off the screen.
"""
import os

from .harness import seed_project

FAILED_EN = "The project could not be deleted: a file is still open. Close it and try again."


def test_a_locked_project_says_on_screen_that_it_could_not_be_deleted(app_factory):
    def seed(home):
        seed_project(home, title="Sleep tips")

    a = app_factory(seed=seed, lang="en")
    a.page.wait_for_timeout(1500)
    a.open_row_menu("Sleep tips", "Delete")      # the row's menu, then the item that asks to confirm
    folder = os.path.join(a.home, "projects")
    os.chmod(folder, 0o500)                      # nothing in it can be removed now
    try:
        a.click_label("Delete", exact=True)      # the confirm dialog's own button
        said = a.wait_for_text("could not be deleted", timeout=10)
        shot = a.shot("/downloads/delete_locked_en.png",
                      proves="the sentence the screen shows when a project's file cannot be removed")
        texts = a.texts()
    finally:
        os.chmod(folder, 0o700)
    assert said, f"the screen never said the delete failed; it says {texts[:400]!r}; frame {shot}"
    assert FAILED_EN in texts, f"the screen said something else: {texts[:400]!r}; frame {shot}"
    assert a.has_text("Sleep tips"), f"the project left the list although it is still on disk; frame {shot}"
    assert os.path.exists(os.path.join(folder, "Sleep-tips.json")) or any(
        f.endswith(".json") for f in os.listdir(folder)), "the test did not lock anything: the file went anyway"
