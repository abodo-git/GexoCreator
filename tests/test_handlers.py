"""Every on_* a control carries must be a real event on its class.

The defect this exists for: Flet 1.1.4's Dropdown has no on_change, and assigning one put a plain
attribute on the instance that nothing calls. The handler never ran, the label it was meant to update
never moved, and there was no error anywhere - it took three attempts to find because the mistake looks
like configuration. The plant at the bottom is that exact line.
"""
import os
import sys

import flet as ft

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check_handlers  # noqa: E402

from tests.test_ui import go, make_project, page  # noqa: F401  (the fixture and the harness)


def test_no_control_in_any_view_carries_an_event_its_class_does_not_have(page, monkeypatch):
    make_project(page, monkeypatch)
    bad = set()
    for view in range(5):
        go(page, view)
        found = list(check_handlers.walk(page.controls))
        # a walk that finds nothing passes everything: the first version of this test looked at an empty
        # tree because page.controls is a list and the walk took the list itself for the root
        assert len(found) > 10, f"view {view}: the walk found {len(found)} controls, so it is not looking"
        for c in found:
            for name in check_handlers.stray(c):
                bad.add(f"view {view}: {type(c).__name__} carries {name}, which is not an event on that class")
    assert not bad, "\n".join(sorted(bad))


def test_the_check_names_the_exact_mistake():
    """The plant: on_chnage, and a real event that must not be reported."""
    d = ft.Dropdown(options=[ft.DropdownOption("a")])
    d.on_chnage = lambda e: None
    assert check_handlers.stray(d) == ["on_chnage"]
    d.on_select = lambda e: None
    assert check_handlers.stray(d) == ["on_chnage"], "a real event was reported as stray"
    t = ft.TextField()
    t.on_change = lambda e: None
    assert check_handlers.stray(t) == [], "a real TextField event was reported as stray"
