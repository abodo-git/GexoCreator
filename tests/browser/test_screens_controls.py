"""Every control on the real screens: inside the viewport, tappable, and not overflowing its box.

Split out of test_screens.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import pytest

from .screen_helpers import (CONTROL_ROLES, ICON_BUTTONS, TITLE_WITH_TRAILING_COMMA,  # noqa: F401
                             VIEWPORT_H, VIEWPORT_W,
                             _box, _seed, _sideways, _walk, seed_project)

def test_every_control_is_inside_the_viewport_with_a_hit_area(app_factory):
    """A control with no hit area, or one hanging off the screen, cannot be tapped by a thumb.
    The failure message names the control and prints the box it got, not a stack."""
    a = app_factory(seed=_seed)
    problems = []
    for screen in _walk(a):
        at_top = a.nodes()
        _sideways(problems, screen, at_top)
        for n in at_top:
            if n["role"] in CONTROL_ROLES and n["y"] < -1:
                problems.append(f"{screen}: {n['role']} {_box(n)} starts above the top of the screen")
            elif n["role"] in CONTROL_ROLES and n["h"] > VIEWPORT_H:
                problems.append(f"{screen}: {n['role']} {_box(n)} is taller than the whole screen")
        if screen != "Publish":      # the publish screen scrolls by design; its list is long
            for n in at_top:
                if n["role"] in CONTROL_ROLES and n["y"] <= VIEWPORT_H < n["y"] + n["h"]:
                    # these four screens fit on a phone, so a control cut by the bottom edge is a
                    # control the thumb cannot reach
                    problems.append(f"{screen}: {n['role']} {_box(n)} is cut by the bottom edge of the screen")
    assert not problems, "\n".join(problems)


def test_the_scene_rows_icon_buttons_are_on_screen_and_tappable(app_factory):
    """The regression this suite exists for: a fixed-width field pushed the icon buttons past the
    right edge, so the tooltip sat there with nothing to tap under it."""
    a = app_factory(seed=_seed)
    a.click_label("Editor project")
    a.click_label("Edit scenes")
    buttons = [n for n in a.nodes() if n["role"] == "button"]
    problems = []
    widest = max((n["w"] for n in a.nodes()), default=0)
    for tip in ICON_BUTTONS:
        spots = [n for n in a.nodes() if n["label"] == tip]
        assert spots, (f"no {tip!r} tooltip on the editor screen: {len(buttons)} button(s) in the tree, "
                       f"the widest thing on the screen is {widest}px in a {VIEWPORT_W}px viewport, "
                       f"and the scene row's field is "
                       f"{[(n['x'], n['w']) for n in a.nodes() if n['label'].startswith('Scene')]}")
        for s in spots:
            near = [b for b in buttons
                    if s["x"] - 6 <= b["x"] + b["w"] / 2 <= s["x"] + s["w"] + 6
                    and s["y"] - 6 <= b["y"] + b["h"] / 2 <= s["y"] + s["h"] + 6]
            if not near:
                problems.append(f"{tip!r} sits at {s['x']},{s['y']} with no button under it")
            elif any(b["w"] < 32 or b["h"] < 32 for b in near):
                problems.append(f"{tip!r} has a button too small to hit: "
                                + ", ".join(f"{b['w']}x{b['h']}" for b in near))
    assert not problems, "\n".join(problems)


def test_no_label_overflows_the_box_it_sits_in(app_factory):
    """Measured from the boxes the browser gave the text, not the size the widget claims: this is
    the check for a banner running off its card, and for a label squeezed into a sliver."""
    a = app_factory(seed=_seed)
    problems = []
    for screen in _walk(a):
        for state in ("top", "bottom"):
            if state == "bottom":
                a.scroll_to_bottom()
            for n in a.nodes():
                if not n["label"] or n["w"] == 0:
                    continue
                if n["x"] < -1 or n["x"] + n["w"] > VIEWPORT_W + 1:
                    problems.append(f"{screen} ({state}): {_box(n)} runs off the {VIEWPORT_W}px width")
                    continue
                if len(n["label"]) >= 40 and "\n" not in n["label"] and n["h"] < 60:
                    # a long sentence has to wrap to this many lines at 5px a character (a floor:
                    # real text is wider); a box shorter than that is a label cut off by its card
                    need = -(-len(n["label"]) * 5 // max(1, n["w"]))
                    if n["h"] < need * 14:
                        problems.append(f"{screen} ({state}): {_box(n)} is cut off: {len(n['label'])} characters "
                                        f"need {need} line(s), at least {need * 14}px, and the box is {n['h']}px tall")
    assert not problems, "\n".join(problems)


def test_tapping_a_project_row_opens_that_project(app_factory):
    """The row's label says it opens the project, so a tap has to open the project."""
    a = app_factory(seed=_seed)
    a.click_label("Editor project")
    assert a.wait_for_text("Edit scenes"), \
        f"the row did not open a project page; the screen says: {a.texts()[:400]}"


def test_the_resume_card_continue_actually_continues(app_factory):
    """A handler-level test cannot see this one: the button existed, said Continue, and did nothing
    because the ListTile row swallowed the tap. The proof is that the pipeline moves on."""
    from gexocreator.core.project import Project
    paths = {}

    def seed(home):
        paths["stopped"] = seed_project(home, stage="script", title="Stopped project")

    a = app_factory(seed=seed)
    a.click_label("Stopped project")
    hint = "stopped before its video"
    assert a.wait_for_text(hint), f"no resume card: {a.texts()[:400]}"
    a.click_label("Continue")
    assert a.wait_for_text_gone(hint), \
        f"Continue left the resume card in place, so the tap did nothing: {a.texts()[:400]}"
    # the project file is named from its title and renamed when the app saves, so read it fresh
    def current_stage():
        import glob, os
        f = glob.glob(os.path.join(a.home, "projects", "*.json"))[0]
        return Project.load(f).stage

    assert a.wait_until(lambda: current_stage() != "script", 30), \
        f"the card went but the project never left the script stage: {a.texts()[:300]}"


def test_the_no_key_card_agrees_with_the_switch_beside_it(app_factory):
    """If the card says turn Demo mode on, the switch must not be on already: a screen that
    contradicts itself reads as the app being broken."""
    a = app_factory()
    a.click_label("New project", exact=True)
    typed = a.type_into(140, 120, "a short idea for the card test")
    assert typed == "a short idea for the card test", f"the idea field took {typed!r}"
    # The switch used to start ON when there was no key, and this line pinned it (2026-12-17). It starts off
    # now - a new install should not be one tap from a stand-in video that looks real - so the test turns it
    # on and off itself and the claim it was written for is unchanged: the card and the switch never disagree.
    assert a.switch_state() == "false", "demo mode should start off when there is no key"
    a.click_switch()
    assert a.switch_state() == "true"
    a.click_switch()
    assert a.switch_state() == "false"
    a.click_label("Generate video")
    assert a.wait_for_text("No Gemini API key yet"), f"no card: {a.texts()[:400]}"
    assert a.switch_state() == "false", \
        f"the card says turn Demo mode on but the switch reads {a.switch_state()!r}"


