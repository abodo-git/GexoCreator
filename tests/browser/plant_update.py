"""A plant: make the app stop painting, and prove the browser tests notice.

The browser tests read the screen. That claim is only worth something if it can fail, so this file can be
put on the app's own path as `sitecustomize.py` before it starts, and it makes `page.update()` raise while
a moving progress bar is on the screen. The app still boots, still navigates, still paints every other
screen; only the run's progress never reaches the browser. A test that asserts the progress line moved then
has to go red, and a test that only looked at Python state would stay green.

Chosen that narrowly on purpose: raising in every `page.update()` would leave a blank window, and a test
that fails because nothing rendered proves nothing about where it looked.
"""
import os

import flet as ft

KIND = os.environ.get("GEXO_PLANT_UPDATE", "")


# `page.controls` is a property over the page's views, so walking `__dict__` alone found no children at
# all and the first plant never bit. These are the attributes a control keeps its children in.
CHILDREN = ("controls", "views", "content", "body", "actions", "title", "subtitle", "leading", "trailing",
            "destination", "footer", "appbar", "navigation_bar", "drawer")


def _moving_bar(c, seen) -> bool:
    if id(c) in seen:
        return False
    seen.add(id(c))
    if isinstance(c, ft.ProgressBar) and getattr(c, "visible", False) and (getattr(c, "value", 0) or 0) > 0:
        return True
    kids = list(getattr(c, "__dict__", {}).values())
    for name in CHILDREN:
        try:
            kids.append(getattr(c, name, None))
        except Exception:
            pass
    for v in kids:
        if isinstance(v, ft.Control):
            if _moving_bar(v, seen):
                return True
        elif isinstance(v, (list, tuple)):
            for x in v:
                if isinstance(x, ft.Control) and _moving_bar(x, seen):
                    return True
    return False


if KIND == "progress":
    _real_update = ft.Page.update

    def update(self, *a, **k):
        if _moving_bar(self, set()):
            raise RuntimeError("planted: page.update() was asked to paint a moving progress bar")
        return _real_update(self, *a, **k)

    ft.Page.update = update
