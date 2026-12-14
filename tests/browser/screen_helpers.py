"""Helpers for the screen tests: boxes, walks, the seeded home, and the sideways report.

Split out of test_screens.py on 2026-12-14, which measured 89.25s for fifteen tests - six seconds under
the runner's 95s cap, so a busy machine put it over and the gate could not size it. Nothing here asserts
anything; every assertion stayed in the test files.
"""

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project

VIEWPORT_W, VIEWPORT_H = 430, 900
CONTROL_ROLES = {"button", "tab", "switch", "textbox", "checkbox", "link"}
ICON_BUTTONS = ("Move up", "Move down", "Delete scene")     # tooltips on the scene row's icon buttons


def _box(n):
    return f"{n['label'][:36]!r} at {n['x']},{n['y']} {n['w']}x{n['h']}"


def _walk(a):
    """Every screen a phone can reach, in the order a thumb reaches them."""
    yield "Projects"
    a.click_label("Editor project")
    yield "Publish"
    a.click_label("Edit scenes")
    yield "Editor"
    a.click_label("New project", exact=True)
    yield "New project"
    a.click_label("Settings", exact=True)
    yield "Settings"


def _seed(home):
    seed_project(home, title="Editor project", backend="stand-in")
    seed_project(home, stage="script", title="Stopped project")


def _sideways(problems, screen, nodes):
    for n in nodes:
        if n["role"] in CONTROL_ROLES and (n["w"] <= 0 or n["h"] <= 0):
            problems.append(f"{screen}: {n['role']} {_box(n)} has no hit area")
        if n["w"] <= 0:
            continue
        if n["x"] < -1 or n["x"] + n["w"] > VIEWPORT_W + 1:
            problems.append(f"{screen}: {_box(n)} runs off the {VIEWPORT_W}px width")


