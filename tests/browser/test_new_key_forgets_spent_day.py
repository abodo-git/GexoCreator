"""A different API key does not inherit what the old key had already spent today.

The bench records a voice model as out of requests until a time, learned from a 429 that one key got. It is
a fact about that key. Saving a different key left the bench in place, so the app kept saying "no requests
left today" for a voice the new key may serve perfectly well - the person pays for a new key and the app
still refuses to record, with a reason that belongs to the key he replaced.
"""
import json
import os
import time

from .harness import seed_project


def test_saving_a_different_key_drops_the_spent_today_bench(app_factory):
    old, new = "old-key-AAAA", "new-key-BBBB"
    voice = "gemini-3.8-flash-tts"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write(old)
        with open(os.path.join(home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: time.time() + 3600},
                       "tts_caps": {voice: 10}}, f)
        return seed_project(home, title="A project", with_video=True)

    a = app_factory(seed=seed, size={"width": 1440, "height": 900})
    a.click_label("Settings", exact=True)
    a.page.wait_for_timeout(1500)
    fields = sorted((n for n in a.nodes() if 35 <= n["h"] <= 70 and n["w"] > 200 and n["role"] != "button"),
                    key=lambda n: n["y"])
    assert len(fields) >= 2, f"the settings screen has no field to type a key into: {a.texts()[:300]}"
    f = fields[0]
    a.type_into(f["x"] + f["w"] // 2, f["y"] + f["h"] // 2, new)
    a.page.wait_for_timeout(300)
    a.click_label("Save", exact=True)
    a.page.wait_for_timeout(1500)

    saved_key = open(os.path.join(a.home, "secrets", "gemini_key"), encoding="utf-8").read().strip()
    assert saved_key == new, f"the typed key never reached the key field: it saved {saved_key!r}"
    s = json.load(open(os.path.join(a.home, "settings.json"), encoding="utf-8"))
    assert not (s.get("tts_bench") or {}).get(voice), (
        f"the new key inherited the old key's spent day: {s.get('tts_bench')}")
    assert not (s.get("tts_caps") or {}).get(voice), (
        f"the new key inherited a cap learned from the old key's refusals: {s.get('tts_caps')}")
