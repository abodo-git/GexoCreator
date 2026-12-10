"""Adding a scene says so, and the thing it says can be undone.

`scene_added` is the message on the undo bar after a scene is added - the only place the app tells the user
that a structural edit happened at all, and the only way back from one. No test had ever rendered it, so the
bar itself, its Undo button and the undo's effect on the project file were all unverified.
"""
import json
import os

import pytest

from .harness import seed_project

WORDS = {
    "ar": {"open": "تعديل المشاهد", "add": 'إضافة مشهد', "added": 'تمت إضافة مشهد',
            "undo": 'تراجع', "publish": 'النشر',
            "last": 'اترك مشهدا واحدا على الأقل.', "delete": 'حذف المشهد'},
    "en": {"open": 'Edit scenes', "add": 'Add scene', "added": 'Scene added',
            "undo": 'Undo', "publish": 'Publish',
            "last": 'Keep at least one scene.', "delete": 'Delete scene'},
}


def _tap(a, label: str) -> dict:
    """Tap the node carrying this tooltip, whatever role the tree gave it.

    The scene row's icon buttons surface with the tooltip as their label but not always as role="button",
    so click_label - which only looks at buttons and tabs - cannot reach them.
    """
    spots = [n for n in a.nodes() if n["label"] == label and n["w"] > 0 and n["h"] > 0]
    assert spots, (f"no {label!r} on the editor screen; the tree says: "
                   f"{[(n['label'][:24], n['w'], n['h']) for n in a.nodes() if n['label']][:16]}")
    box = min(spots, key=lambda n: n["w"] * n["h"])
    before = a.snapshot()
    a.page.mouse.click(box["x"] + box["w"] / 2, box["y"] + box["h"] / 2)
    a.settled(changed_from=before)
    return box


def _scene_count(home: str) -> int:
    d = os.path.join(home, "projects")
    files = [f for f in os.listdir(d) if f.endswith(".json")]
    assert len(files) == 1, f"expected one project on disk, found {files}"
    with open(os.path.join(d, files[0]), encoding="utf-8") as f:
        return len(json.load(f).get("scenes") or [])


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (360, 800, "en"), (1440, 900, "en")])
def test_adding_a_scene_says_so_and_the_undo_takes_it_back(app_factory, w, h, lang):
    wd = WORDS[lang]
    a = app_factory(seed=lambda home: seed_project(home, title="A project to edit"),
                    lang=lang, size={"width": w, "height": h})
    assert a.wait_for_text("A project to edit", timeout=8), (
        f"the seeded project never appeared on the projects screen: {a.texts()[:300]}")
    a.click_label("A project to edit")
    a.click_label(wd["publish"])
    a.click_label(wd["open"])
    assert _scene_count(a.home) == 1, "the seeded project did not start with one scene"

    a.click_label(wd["add"])
    # the file on disk is what this asserts, and the app writes it on its own thread: wait for the write,
    # not for a fixed 800ms after the tap
    added_on_disk = a.wait_until(lambda: _scene_count(a.home) == 2, timeout=8)
    shot = a.shot(f"/downloads/scene_added_{lang}{w}.png",
                  proves=f"the undo bar after adding a scene, at {w} in {lang}")
    assert added_on_disk, (
        f"Add scene did not add a scene to the project file: {a.texts()[:400]}; frame {shot}")
    texts = a.texts()
    assert wd["added"] in texts, (
        f"the app added a scene without saying so, so the only way to notice or undo it is to go looking: "
        f"{texts[:600]}; frame {shot}")
    ns = a.nodes()
    boxes = [n for n in ns if wd["added"] in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, (f"no box carries the message; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the undo bar runs past the {w}px viewport: {box}; frame {shot}")
    assert box["y"] + box["h"] <= h, (
        f"the undo bar is below the bottom of the {h}px screen: {box}; frame {shot}")

    a.click_label(wd["undo"])
    undone_on_disk = a.wait_until(lambda: _scene_count(a.home) == 1, timeout=8)
    shot2 = a.shot(f"/downloads/scene_undone_{lang}{w}.png",
                   proves=f"the same screen after Undo, at {w} in {lang}")
    assert undone_on_disk, (
        f"Undo said nothing and changed nothing: the project still has 2 scenes; frame {shot2}")
    assert wd["added"] not in a.texts(), (
        f"the undo bar is still on screen after it was used: {a.texts()[:400]}; frame {shot2}")


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (1440, 900, "en")])
def test_deleting_the_last_scene_says_why_it_stays(app_factory, w, h, lang):
    """The rule is that a video keeps one scene. The button that would break it stays live and explains.

    A greyed trash icon states the rule without saying it, and a disabled widget is not a guard: it covers
    this one caller and nothing else. So the tap has to reach the handler, the handler has to refuse, and the
    refusal has to be on screen - and the project file must still have its scene.
    """
    wd = WORDS[lang]
    a = app_factory(seed=lambda home: seed_project(home, title="A project to edit"),
                    lang=lang, size={"width": w, "height": h})
    assert a.wait_for_text("A project to edit", timeout=8), (
        f"the seeded project never appeared on the projects screen: {a.texts()[:300]}")
    a.click_label("A project to edit")
    a.click_label(wd["publish"])
    a.click_label(wd["open"])
    assert _scene_count(a.home) == 1, "the seeded project did not start with one scene"
    _tap(a, wd["delete"])
    shot = a.shot(f"/downloads/last_scene_{lang}{w}.png",
                  proves=f"the refusal after tapping delete on the only scene, at {w} in {lang}")
    assert wd["last"] in a.texts(), (
        f"tapping delete on the only scene said nothing, so the rule is invisible and the tap looks broken: "
        f"{a.texts()[:600]}; frame {shot}")
    assert _scene_count(a.home) == 1, f"the only scene was deleted from the project file; frame {shot}"
    ns = a.nodes()
    boxes = [n for n in ns if wd["last"] in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, (f"no box carries the refusal; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w and box["y"] + box["h"] <= h, (
        f"the refusal is off the {w}x{h} screen: {box}; frame {shot}")
