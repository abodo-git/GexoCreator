"""Every on_* a control carries has to be a real event on its class.

Flet 1.1.4's Dropdown has no on_change. Assigning one did not raise: it put a plain attribute on the
instance that nothing ever calls, so the handler that was supposed to update a label never ran and the
screen kept announcing the value the form opened with. No exception, no warning, no log - the failure
looked exactly like configuration, which is why it took three attempts to see.

The difference is mechanical, so it can be checked: a real event is an attribute of the class, and a
stray one lands in the instance's own __dict__ and nowhere else.
"""
from __future__ import annotations

import flet as ft

CHILDREN = ("controls", "views", "content", "body", "actions", "title", "subtitle", "leading", "trailing",
            "destination", "footer", "appbar", "navigation_bar", "drawer")


def stray(control) -> list[str]:
    """The on_* names this control carries that its class does not have."""
    cls = type(control)
    return sorted(k for k in vars(control) if k.startswith("on_") and not hasattr(cls, k))


def walk(root):
    """Every control under `root`, children found the two ways Flet keeps them."""
    seen = set()
    stack = list(root) if isinstance(root, (list, tuple)) else [root]
    while stack:
        c = stack.pop()
        if not isinstance(c, ft.Control) or id(c) in seen:
            continue
        seen.add(id(c))
        yield c
        kids = list(vars(c).values())
        for name in CHILDREN:
            try:
                kids.append(getattr(c, name, None))
            except Exception:
                pass
        for v in kids:
            if isinstance(v, ft.Control):
                stack.append(v)
            elif isinstance(v, (list, tuple)):
                stack.extend(x for x in v if isinstance(x, ft.Control))
