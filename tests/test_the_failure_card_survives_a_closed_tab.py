"""A failure has to be shown even when nobody is looking at the page any more.

Measured 2026-12-18 on a five-scene UI run with a live key: the voice quota ran out mid-run, the app tried to
show its problem card, and the card itself crashed -

    File "gexocreator/ui/app.py", line 1064, in show_problem_card
      page.run_task(later)
    AttributeError: 'NoneType' object has no attribute 'loop'

- because the browser page had been closed a moment earlier and Flet's page had no session connection left.
The result was the worst possible one: the run stopped, the project sat at stage "script" with one line
voiced, and the app showed nothing at all. The person sees a video that quietly stopped, which is exactly the
failure the card exists to prevent.

Scrolling the card into view is a nicety. Showing it is not. So the scroll gets its own guarded function, and
a page that is gone can only cost the scroll.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.ui import app as ui          # noqa: E402


class DeadPage:
    """A Flet page whose browser went away: exactly what run_task hit on 2026-12-18."""

    def run_task(self, coro):
        if asyncio.iscoroutine(coro):
            coro.close()
        raise AttributeError("'NoneType' object has no attribute 'loop'")


class Scroller:
    def __init__(self):
        self.asked = []

    async def scroll_to(self, offset=0, duration=0):
        self.asked.append(offset)


def test_scrolling_a_card_into_view_never_raises_on_a_dead_page():
    ui.scroll_later(DeadPage(), Scroller(), to_end=True)     # must not raise


def test_a_page_that_has_gone_costs_only_the_scroll_and_nothing_else():
    """The function returns whether it managed to ask; the caller does not branch on it, but the answer has to
    exist so a test can tell 'asked' from 'could not ask'."""
    scroller = Scroller()
    assert ui.scroll_later(DeadPage(), scroller, to_end=False) is False
    assert scroller.asked == []


def test_a_live_page_still_gets_its_scroll():
    class LivePage:
        def __init__(self):
            self.tasks = []

        def run_task(self, coro):
            self.tasks.append(coro)

    page, scroller = LivePage(), Scroller()
    assert ui.scroll_later(page, scroller, to_end=True) is True
    assert page.tasks, "a live page was not asked to scroll at all"
    for t in page.tasks:
        if asyncio.iscoroutine(t):
            t.close()
