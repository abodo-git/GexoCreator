"""The only way out of a damaged project file must not lie when it does not work.

The unreadable row's delete button calls os.remove inside `except OSError: pass` and then says "Project
deleted" either way. On a read-only folder, or a file another program holds open, nothing was removed, the
screen said it was, and the row came back on the next render with no explanation. The row exists because
the project behind it cannot be opened: a person who cannot delete it has no way out of it at all, and no
way to know why.
"""
import os

from .harness import seed_project

# the whole sentence, so the i18n coverage guard can find it by exact text
EXPECTED = "The damaged file could not be deleted: {reason}"
FAILED_EN = "could not be deleted"


def _damage(home: str, name: str) -> str:
    path = os.path.join(home, "projects", name)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"id": "half-written", "title": "A save that stopped')
    return path


def test_a_damaged_file_that_cannot_be_removed_says_so(app_factory):
    def seed(home):
        seed_project(home, title="A project that loads")
        _damage(home, "half-written.json")

    a = app_factory(seed=seed, lang="en")
    a.page.wait_for_timeout(1500)
    folder = os.path.join(a.home, "projects")
    os.chmod(folder, 0o500)                       # nothing in it can be removed now
    try:
        a.click_label("Delete", exact=True)
        said = a.wait_for_text(FAILED_EN, timeout=10)
        shot = a.shot("/downloads/broken_file_locked_en.png",
                      proves="the sentence the screen shows when a damaged project file cannot be removed")
        texts = a.texts()
    finally:
        os.chmod(folder, 0o700)
    assert said, f"the screen never said the file could not be deleted; it says {texts[:400]!r}; frame {shot}"
    assert os.path.exists(os.path.join(folder, "half-written.json")), (
        "the test did not lock anything: the file went anyway")
