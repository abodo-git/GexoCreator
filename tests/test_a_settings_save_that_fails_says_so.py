"""A Save that could not write must not look saved.

The settings screen's Save handler writes the secrets and the settings file and then says "Done". Nothing catches
a failure to write: a read-only home, a full disk or a permissions change raises out of the click handler, the
confirmation never appears, and the screen says nothing at all. He pasted his Gemini key, pressed Save, saw
nothing, and on the next launch the key is gone - with no moment in between where the app told him it was never
stored.
"""
from tests.test_ui import button, click, field, go, page, snack_text  # noqa: F401
from gexocreator.core import config


def test_a_settings_save_that_cannot_write_says_so(page, monkeypatch):
    go(page, 3)                                  # the settings view
    field(page, "Gemini API key").value = "AIza-not-a-real-key"

    def boom(_st):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(config, "save_settings", boom)

    click(page, button(page, "Save"))            # must not raise out of the handler

    said = snack_text(page)
    assert "Done" != said.strip(), f"the app said Done while nothing was written: {said!r}"
    assert "could not be saved" in said.lower(), said


def test_the_sentence_says_the_key_was_not_stored():
    from gexocreator.core.i18n import t
    assert t("en", "settings_not_saved") == ("the settings could not be saved, so the key was not stored")
    assert t("ar", "settings_not_saved") == ("تعذّر حفظ الإعدادات، فلم يُخزَّن المفتاح")
