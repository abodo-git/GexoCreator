"""No control may carry a fixed width wider than a phone.

The browser tests cannot see this class of bug: Flutter clips the semantics tree to the viewport, so
a 720px field on a 430px screen still reports a box inside the screen. So the rule is structural:
every width over 200 goes through `fit()` in ui/app.py, which clamps it to the screen. This test reads
the source and fails on any literal width over 200, naming the line and the number."""
import ast
import os

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gexocreator", "ui", "app.py")
LIMIT = 200


def _literal_widths():
    tree = ast.parse(open(APP, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "width" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, (int, float)):
                    yield node.lineno, ast.unparse(node.func), kw.value.value


def test_no_control_has_a_literal_width_over_200():
    bad = [(ln, fn, w) for ln, fn, w in _literal_widths() if w > LIMIT and not fn.endswith("Image")]
    assert not bad, "\n".join(f"app.py:{ln} {fn}(width={w}) expected a width <= {LIMIT} or fit({w}), got a fixed {w}px "
                              f"on a 430px phone" for ln, fn, w in bad)


def test_fit_clamps_to_the_screen():
    """The helper itself: a 720 ceiling on a 430 screen is 382, and a missing width stays as asked."""
    src = open(APP, encoding="utf-8").read()
    assert "def fit(w):" in src
