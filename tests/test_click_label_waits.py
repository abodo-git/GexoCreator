"""A button that has not been drawn yet is not a missing button.

Measured 2026-12-11/12: tests/browser/test_ar_card.py passed every test alone (three times) and failed one or
two when the file ran whole, always at a test's second click - open the project, then click the resume button
that exists only once the project screen has drawn. The clicker sampled the buttons once and raised. The same
commit that closed green on dbefe19 fails the same way today, so the red was the race, not the app.

The clicker waits now. This pins it without a browser: the button appears on the third sample, and the clicker
has to still be looking by then.
"""
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def harness():
    spec = importlib.util.spec_from_file_location("harness_under_test",
                                                  os.path.join(ROOT, "tests", "browser", "harness.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _El:
    def __init__(self, label):
        self._label = label

    def get_attribute(self, name):
        return self._label if name == "aria-label" else None

    def text_content(self):
        return self._label

    def click(self, force=False):
        self.clicked = True


class _Locator:
    def __init__(self, page):
        self._page = page

    def count(self):
        return len(self._page.labels)

    def nth(self, j):
        return _El(self._page.labels[j])


class _Page:
    """Buttons arrive only after `after_samples` looks, the way a screen that is still drawing does."""

    def __init__(self, labels, after_samples=3):
        self.labels = []
        self._pending = list(labels)
        self._after = after_samples
        self._looks = 0
        self.waits = 0

    def locator(self, selector):
        self._looks += 1
        if self._looks > self._after and self._pending:
            self.labels.append(self._pending.pop(0))
        return _Locator(self)

    def wait_for_timeout(self, ms):
        self.waits += 1

    def evaluate(self, js):
        return "screen-1"


def _app(page, h=None):
    h = h or harness()
    a = object.__new__(h.AppPage)
    a.page = page
    a.settled = lambda changed_from=None, timeout=None: True
    a.snapshot = lambda: "screen-0"
    a.texts = lambda: ["the screen as it stood"]
    return a


def test_a_button_that_arrives_late_is_clicked_not_reported_missing():
    page = _Page(["متابعة"], after_samples=3)
    a = _app(page)
    assert a.click_label("متابعة") is True, "the clicker gave up before the button was drawn"
    assert page.waits >= 3, f"it did not wait at all: {page.waits}"


def test_the_wait_is_recorded_and_the_report_names_the_longest_one():
    h = harness()
    h.CLICK_WAITS.clear()
    page = _Page(["متابعة"], after_samples=3)
    a = _app(page, h)
    a.click_label("متابعة")
    r = h.click_wait_report()
    assert r["count"] == 1, r
    assert r["longest"] == "متابعة", r
    assert r["max"] >= 0, r
    assert r["finding"] is False, f"a quick wait is not a finding: {r}"


def test_a_wait_that_only_just_made_it_is_reported_as_a_finding():
    h = harness()
    h.CLICK_WAITS.clear()
    h._record_click_wait("بطيء", 12.5, 15.0)
    h._record_click_wait("سريع", 0.2, 15.0)
    r = h.click_wait_report()
    assert r["count"] == 2 and r["max"] == 12.5 and r["near_bound"] == 1, r
    assert r["finding"] is True, "a wait inside the last fifth of the bound is a finding, not a pass"


def test_a_button_that_never_arrives_still_raises_and_shows_the_screen():
    page = _Page([], after_samples=999)
    a = _app(page)
    with pytest.raises(AssertionError) as e:
        a.click_label("متابعة", timeout=0.2)
    assert "no button labelled" in str(e.value)
    assert "the screen as it stood" in str(e.value), "a failure has to carry the screen it saw"
