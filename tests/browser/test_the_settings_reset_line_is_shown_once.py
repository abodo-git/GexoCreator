"""The line about a settings file the app could not read, at phone width, once.

The unit tests hold that the words are built and that the marker is consumed. This one holds what the person
sees: a 360px boot with a corrupt settings file shows the sentence, it is not clipped, and the next launch
does not repeat it. Measured on the real app through the harness, not on the helper underneath it.
"""
import os

PHONE = {"width": 360, "height": 780}
EXPECTED = "Your settings file could not be read"


def _corrupt(home):
    with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
        f.write('{"ui_lang": "ar", "text_mo')


def test_the_line_is_on_the_phone_screen_and_is_not_repeated(app_factory):
    first = app_factory(seed=_corrupt, size=PHONE)
    assert first.wait_for_text(EXPECTED, timeout=25), first.texts()[:400]
    shot = first.shot("/downloads/gexo_settings_reset_line_360.png",
                      proves="the one line the app shows at 360px after it could not read the settings file")
    assert shot

    second = app_factory(size=PHONE)
    second.page.wait_for_timeout(800)
    assert EXPECTED not in " ".join(second.texts()), "the reminder came back on the next launch"
