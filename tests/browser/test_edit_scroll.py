"""A structural edit at the bottom of the scene form keeps the user where they were.

Add scene, delete and move all sit at the bottom of a long form. Every one of them rebuilds the whole view,
and a rebuilt scroll view starts at the top, so after every edit the user was thrown back to the top and had
to find their place again. This measures the offset across the edit, in the app's own scrolling element.
"""
import json
import os

import pytest

from .harness import seed_project

WORDS = {
    "ar": {"open": 'تعديل المشاهد', "add": 'إضافة مشهد', "publish": 'النشر'},
    "en": {"open": 'Edit scenes', "add": 'Add scene', "publish": 'Publish'},
}


def _seed_three(home):
    """Three scenes: enough form that a 360px screen cannot show it all at once."""
    path = seed_project(home, title="A long form")
    from gexocreator.core.project import Project, Scene
    p = Project.load(path)
    p.scenes = [Scene(title=f"Scene {i + 1}", narration=f"Narration for scene {i + 1}.",
                      bullets=["Alpha", "Beta"], duration=6.0) for i in range(3)]
    p.save(path)
    return path


def _form_offset(a):
    """The scrollTop of the region that holds the form: the tallest scrolling region on the screen."""
    regions = [r for r in a.scrollers() if r[0] > r[1]]
    assert regions, f"nothing on this screen scrolls: {a.scrollers()}"
    return max(regions, key=lambda r: r[0])


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (360, 800, "en")])
def test_adding_a_scene_at_the_bottom_keeps_the_form_where_it_was(app_factory, w, h, lang):
    wd = WORDS[lang]
    a = app_factory(seed=_seed_three, lang=lang, size={"width": w, "height": h})
    a.page.wait_for_timeout(1500)
    a.click_label("A long form")
    a.click_label(wd["publish"])
    a.click_label(wd["open"])
    a.page.wait_for_timeout(800)
    a.scroll_to_bottom()
    before = _form_offset(a)
    shot_before = a.shot(f"/downloads/edit_scroll_before_{lang}{w}.png",
                         proves=f"the bottom of the scene form before an edit, at {w} in {lang}")
    assert before[2] > 100, (
        f"the form did not scroll, so there is nothing to preserve: {before}; frame {shot_before}")

    a.click_label(wd["add"])
    a.page.wait_for_timeout(1500)
    after = _form_offset(a)
    shot_after = a.shot(f"/downloads/edit_scroll_after_{lang}{w}.png",
                        proves=f"the same screen after Add scene, at {w} in {lang}")
    assert after[2] >= before[2] - 40, (
        f"adding a scene threw the form back to the top: scrollTop {before[2]} before, {after[2]} after "
        f"(scrollHeight {before[0]} -> {after[0]}); frames {shot_before} and {shot_after}")
    assert after[2] > 0.5 * before[2], (
        f"adding a scene moved the form most of the way back up: {before[2]} -> {after[2]}; "
        f"frames {shot_before} and {shot_after}")
    # keeping the place is only half of it: the undo bar has to be visible from where the user now is, or the
    # edit is confirmed off screen and the way back from it is somewhere they cannot see
    said = {"ar": "تمت إضافة مشهد", "en": "Scene added"}[lang]
    spots = [n for n in a.nodes() if said in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert spots, (f"no box carries the undo message; frame {shot_after}")
    box = min(spots, key=lambda n: n["w"] * n["h"])
    assert box["y"] >= 0 and box["y"] + box["h"] <= h, (
        f"the undo bar is off screen at y={box['y']} after an edit made at the bottom of the form, so the "
        f"message and its Undo are invisible exactly when they are needed; frame {shot_after}")
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the undo bar runs past the {w}px viewport: {box}; frame {shot_after}")
