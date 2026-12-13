"""The control that takes back a commitment has to say which commitment it takes back.

Two scheduled posts sit in the queue. Both cancel buttons were unnamed 40x40 boxes, and each row's own label
began with the button's word ("Cancel, First pack, Telegram channel, 2030-..."), so a screen reader heard two
rows that both start with Cancel and no control it could name. A person cancelling the wrong one is told
"Canceled" either way: he cannot tell which post he just took back, and the app cannot tell him.

Measured 2026-12-14: pressing the first row's box does cancel the first item, so the wiring was right; what
was missing was the name that binds a control to the row it acts on. That binding is the test: the button
named for the SECOND row must cancel the second item and leave the first alone.
"""
import json
import os

import pytest

from .harness import seed_project

NAMES = {"en": "Cancel the post for", "ar": "إلغاء منشور"}


def _seed(home):
    a = seed_project(home, title="First pack", with_video=True)
    b = seed_project(home, title="Second pack", with_video=True)
    items = [
        {"id": "aaaa1111", "project": a, "platform": "telegram", "title": "First pack",
         "when": "2030-01-02T09:30:00+02:00", "status": "pending", "result": "",
         "promised": "remind", "happened": ""},
        {"id": "bbbb2222", "project": b, "platform": "telegram", "title": "Second pack",
         "when": "2030-01-03T09:30:00+02:00", "status": "pending", "result": "",
         "promised": "remind", "happened": ""},
    ]
    json.dump(items, open(os.path.join(home, "schedule.json"), "w"), indent=2)
    return [a, b]


def _ids(home):
    try:
        return [i.get("id") for i in json.load(open(os.path.join(home, "schedule.json")))]
    except FileNotFoundError:
        return []


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_the_cancel_button_names_the_post_it_takes_back(app_factory, lang):
    a = app_factory(seed=_seed, lang=lang, size={"width": 360, "height": 800})
    a.page.wait_for_timeout(2000)
    assert _ids(a.home) == ["aaaa1111", "bbbb2222"], f"the queue did not start with both posts: {_ids(a.home)}"

    named = [n for n in a.nodes("button") if "Second pack" in n["label"] and n["w"] < 300]
    assert named, (f"no cancel button names the post it takes back; the buttons were "
                   f"{[(n['label'][:40], n['w'], n['h']) for n in a.nodes('button')][:8]}")
    btn = named[0]
    assert NAMES[lang] in btn["label"], (
        f"the cancel button does not say what it cancels: {btn['label']!r}")
    assert btn["w"] >= 48 and btn["h"] >= 48, (
        f"the cancel button measures {btn['w']}x{btn['h']}, under the 48px minimum, on the control that "
        f"takes back a commitment")

    shot = a.shot(f"/downloads/cancel_named_{lang}_360.png",
                  proves=f"the scheduled queue's cancel control, named for the post it cancels, at 360 in {lang}")
    a.page.mouse.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    a.page.wait_for_timeout(1200)
    assert _ids(a.home) == ["aaaa1111"], (
        f"pressing the cancel named for the second post left {_ids(a.home)}: the name and the row do not "
        f"agree; frame {shot}")
