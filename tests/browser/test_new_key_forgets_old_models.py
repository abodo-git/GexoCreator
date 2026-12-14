"""A different API key must not inherit the model list the old key answered with.

"Test the key" stores what that key can serve (settings.text_ok / tts_ok), and the failure card uses it to
offer a switch to a model that was verified available. Those lists are a fact about one key. Saving a
different key left them in place, so the card could offer a model the new key does not serve - a promise
measured against somebody else's key - and the person spends a request to learn the app was wrong.

A test that fails for a cause nobody chose is as bad as one that passes for one.
"""
import json
import os

from .harness import seed_project


def test_saving_a_different_key_drops_the_verified_model_lists(app_factory):
    old = "old-key-AAAA"
    new = "new-key-BBBB"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write(old)
        with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "text_ok": ["gemini-3.8-flash"], "tts_ok": ["gemini-3.8-flash-tts"]}, f)
        return seed_project(home, title="A project", with_video=True)

    a = app_factory(seed=seed, size={"width": 1440, "height": 900})
    a.click_label("Settings", exact=True)
    a.page.wait_for_timeout(1500)
    # the fields carry no accessible name of their own; the second one down is the API key
    fields = sorted((n for n in a.nodes() if 35 <= n["h"] <= 70 and n["w"] > 200 and n["role"] != "button"),
                    key=lambda n: n["y"])
    assert len(fields) >= 2, f"the settings screen has no field to type a key into: {a.texts()[:300]}"
    field = fields[0]
    a.type_into(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2, new)
    a.page.wait_for_timeout(300)
    a.click_label("Save", exact=True)
    a.page.wait_for_timeout(1500)

    # the key itself must have changed, or this test would pass on a screen that dropped the lists for some
    # other reason - the first version of it typed into the text-model field and failed for the wrong cause
    saved_key = open(os.path.join(a.home, "secrets", "gemini_key"), encoding="utf-8").read().strip()
    assert saved_key == new, f"the typed key never reached the key field: it saved {saved_key!r}"
    s = json.load(open(os.path.join(a.home, "settings.json"), encoding="utf-8"))
    assert "text_ok" not in s and "tts_ok" not in s, (
        f"a different key inherited the model list measured against the old one: {s}")
