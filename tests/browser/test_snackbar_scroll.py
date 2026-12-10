"""The confirmation must not move the page it is confirming on.

Measured on the app before this test existed, at 1440 with the platform list scrolled to its bottom: a
confirmation shortened the page's scrollable extent by 50px while it was up, the scroll offset was clamped
50px short, and it was not restored when the bar went. So pressing Schedule on the last row moved the content,
and left it moved.

Two assertions, because they catch different things and cost nothing together:

* the offset the page is left at when the bar has gone, read without scrolling, against the offset it was
  scrolled to before the bar. This is the jump, and it is what goes red on the build this test was written
  against;
* the reachable bottom before against the reachable bottom after. Weaker for this mechanism, since further
  scrolling recovers the 50px - and it is the one that would catch a future change that shortens the extent
  for good.

The offset comes from the page's own scroller through the DOM, which is a proxy for Flutter's layout and does
not describe it while an overlay is up. It is read only with no bar on screen, which is when the two agree.
"""
import time

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

BAD = "Invalid time"          # an empty time field: the press shows the bar and changes nothing else
# Read by extent, not by computed overflow. Measured with the confirmation bar up, the list's own semantics
# node carried scrollHeight 1369 / clientHeight 705 and a computed overflowY of "hidden" - so a predicate
# that asked for scroll/auto found nothing, and the test reported "the list did not render" for eight
# seconds while the list was on screen and scrolling. The widget tree had the scroller; the DOM did not
# describe it the way this read expected.
SCROLLER = ("() => {const es = Array.from(document.querySelectorAll('flt-semantics'))"
            ".filter(e => e.scrollHeight > e.clientHeight + 4)"
            ".sort((a, b) => b.scrollHeight - a.scrollHeight);"
            "return es.length ? [es[0].scrollTop, es[0].scrollHeight, es[0].clientHeight] : null;}")


def _wait_for_list(a, timeout: float = 8.0) -> None:
    """The Words project screen renders in stages: the tap lands, the home list stays up, then the list
    builds its scroller. Measured, the scroller exists 0.70s after the tap and the home screen is still drawn
    at 0.20s, so this is a normal navigation and not a blank screen - but a test that measures a scroll has
    to wait for the thing it measures to exist rather than for the screen to stop changing."""
    assert a.wait_until(lambda: a.page.evaluate(SCROLLER) is not None, timeout=timeout), (
        f"the platform list never rendered a scrollable region; the screen says: {a.texts()[:400]}")


# Measured with the confirmation up, four runs in fifteen: the offset was clamped 50px short 0.027 to 0.040s
# after the bar appeared and held there, unmoving, until 3.696 to 3.787s. So the restore window this wait has
# to outlast is 3.8s, and 4.5s is that with room. The other eleven runs never dipped at all.
RESTORE_WINDOW = 4.5


def _offset_settled(a, before: int, quiet: float = 0.4, restore: float = RESTORE_WINDOW,
                    timeout: float = 9.0, clock=time.time) -> int:
    """The offset once the page has stopped moving, read without touching the scroll.

    Still is not settled. The restore that puts the list back runs after the bar goes, so a read taken the
    instant the text disappears catches the page mid-restore - but a clamped offset is also still, and it
    holds still for 3.7s before anything restores it. A wait that returned the first value it saw twice
    therefore returned the clamped one, and this test failed about one run in eight on timing alone.

    So the value has to be told apart, not sampled until it stops moving: anything at `before` is settled as
    soon as it holds, and anything below it is a clamped value and is only accepted once the restore window
    has passed. The wait still has to be able to fail: a page that never comes back keeps reading the
    clamped value, the window passes, and that value is returned to fail the comparison it was read for.
    """
    start = clock()
    end = start + timeout
    last = None
    while clock() < end:
        got = a.page.evaluate(SCROLLER)
        if got is not None:
            now = int(got[0])
            if last is not None and now == last:
                if now >= before or clock() - start >= restore:
                    return now
            last = now
        a.page.wait_for_timeout(int(quiet * 1000))
    return _offset(a)


def _offset(a) -> int:
    """The scroll offset as it stands, without touching the scroll."""
    got = a.page.evaluate(SCROLLER)
    assert got, "no scrollable region on the page: the list did not render, so nothing was measured"
    return int(got[0])


def test_a_confirmation_does_not_move_the_page_it_confirms(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    _wait_for_list(a)
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2)
    a.settled()
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.settled()

    a.wheel_bottom()
    before = _offset(a)

    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and n["y"] > 600), None)
    assert sched, "no Schedule button near the bottom of the list"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")
    shot = a.shot("/downloads/snackbar_scroll_1440.png",
                  proves="the confirmation is on screen and the platform list behind it has not moved")
    assert a.wait_for_text_gone(BAD, timeout=8), (
        "the confirmation was still on screen, so its effect on the page was not over")

    left_at = _offset_settled(a, before)
    assert left_at == before, (
        f"the page moved when a confirmation appeared: it was scrolled to {before} and the bar left it at "
        f"{left_at}, so the content the user was reading jumped and stayed jumped. A bar that takes room in "
        f"the page shortens its scrollable extent while it is up, the offset is clamped, and nothing restores "
        f"it; frame {shot}")

    a.wheel_bottom()
    again = _offset(a)
    assert again == before, (
        f"the reachable bottom of the list changed: {before} before the bar, {again} after it, so the extent "
        f"itself is shorter now; frame {shot}")
    print(f"\noffset {before} before the bar, {left_at} left after it, {again} reachable again; frame {shot}")


def test_a_confirmation_does_not_yank_a_list_the_user_is_reading(app_factory):
    """The restore that keeps the end of the list in place must not fire on a list the user is part-way down.

    This is the guard on the fix itself: the app puts the list back at its end after a flush, and a version
    of that which also wrote an offset back over a mid-list scroll would be worse than the 50px jump it
    fixes. Measured here: scrolled to a fraction of the list, press Schedule, and the offset is exactly what
    the user left it at, before and after the confirmation.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    _wait_for_list(a)
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2)
    a.settled()
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.settled()

    a.scroll_frac(0.45)
    a.settled()
    mine = _offset(a)
    assert mine > 0, f"the list did not scroll, so there is no mid-list position to protect: offset {mine}"

    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and 60 < n["y"] < 700), None)
    assert sched, f"no Schedule button on screen at offset {mine}; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")
    assert a.wait_for_text_gone(BAD, timeout=8), (
        "the confirmation was still on screen, so its effect on the page was not over")

    left_at = _offset_settled(a, mine)
    # A couple of pixels is Flutter rounding the same position after a relayout, and it is not what this
    # test is about: the defect is 50px and a restore over a mid-list scroll would land the list at its end,
    # hundreds of pixels away. Anything in between means something wrote an offset back over the user.
    assert abs(left_at - mine) <= 4, (
        f"a confirmation moved a list the user was reading part-way down: {mine} -> {left_at}. The restore "
        f"that keeps the end of the list in place must not touch a list that is not at its end")
    print(f"\nmid-list offset {mine} before the bar, {left_at} after it")


def _raise_bar(a):
    """Press Schedule with an empty time field: the confirmation appears and nothing else changes."""
    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and n["y"] > 600), None)
    assert sched, f"no Schedule button at the end of the list; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")


def _empty_time_and_wheel_to_the_end(a):
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2)
    a.settled()
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.settled()
    a.wheel_bottom()


def test_the_page_stays_live_under_the_confirmation(app_factory):
    """The bar covers nothing it does not own: a tap on it does nothing, a tap beside it lands.

    The confirmation used to be a SnackBar shown through page.show_dialog, which is a dialog route, and while
    it was up the page was frozen: a click on Settings did not navigate and a wheel did not move the list.
    It is a container in page.overlay now, so nothing outside its own rectangle is blocked - which puts the
    risk the other way, that a tap aimed at the bar lands on whatever button sits underneath it. Both halves
    are asserted here, on canvas coordinates rather than semantics nodes, because a modal route and a
    swallowed input look the same from a semantics click and only one of them is a bug.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    _wait_for_list(a)
    _empty_time_and_wheel_to_the_end(a)
    _raise_bar(a)

    # a tap on the bar itself: it must be absorbed, so the publish view is still showing afterwards
    a.page.mouse.click(720, 798)          # inside the bar's rectangle, 776..819 by 440..999
    a.settled()
    assert a.has_text(BAD) or a.has_text("Words project"), (
        f"a tap on the bar did nothing visible, which is what it should do, but the screen changed: "
        f"{a.texts()[:400]}")

    # a tap beside it, on the Settings tab, must land
    a.page.mouse.click(1260, 860)
    assert a.wait_for_text("Setting", timeout=8), (
        f"a tap on the Settings tab did not navigate while a confirmation was up, so the page is not live "
        f"under the bar; the screen says: {a.texts()[:400]}")
    print("\ntap on the bar absorbed, tap on Settings landed")


def test_the_user_can_scroll_under_the_confirmation_and_keeps_where_they_stop(app_factory):
    """With the bar up the wheel works, and when the bar goes the user is still where they chose.

    This is the case the restore has to survive: the bar's removal is another flush, and a restore that ran
    on "the list was at its end when the message was raised" would pull the user back to the end four seconds
    after they scrolled away. The restore only runs while the list is still at its end, and this test is what
    holds that.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    _wait_for_list(a)
    _empty_time_and_wheel_to_the_end(a)
    at_end = _offset(a)
    _raise_bar(a)

    a.page.mouse.move(720, 400)
    for _ in range(6):
        a.page.mouse.wheel(0, -800)
        a.page.wait_for_timeout(150)
    a.settled()
    chosen = _offset(a)
    assert chosen < at_end - 100, (
        f"the wheel did not move the list while the confirmation was up: {at_end} -> {chosen}. The bar is a "
        f"container in the overlay, not a dialog, so it must not block the page underneath it")

    assert a.wait_for_text_gone(BAD, timeout=8), "the confirmation never went away"
    a.settled()
    left_at = _offset_settled(a, chosen)
    assert abs(left_at - chosen) <= 4, (
        f"the bar's removal pulled the user back: they scrolled to {chosen} while it was up and were left at "
        f"{left_at}, so the restore undid their own scroll instead of leaving it alone")
    print(f"\nscrolled under the bar to {chosen} from {at_end}, left at {left_at}")

NODE = """() => { const es = Array.from(document.querySelectorAll('flt-semantics'))
  .filter(e => e.scrollHeight > e.clientHeight + 4).sort((a, b) => b.scrollHeight - a.scrollHeight);
  if (!es.length) return null; const e = es[0]; const r = e.getBoundingClientRect();
  return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
          top: Math.round(e.scrollTop), sh: e.scrollHeight, ch: e.clientHeight}; }"""


def _list_node(a):
    """The scrolling box itself, by its rectangle, so a scroll can be attributed to the list and not to
    whatever else on the page happens to be scrollable - the caption textarea is 76 by 76 and a helper that
    moves that one instead has moved nothing a person is looking at."""
    return a.page.evaluate(NODE)


def test_the_harness_moves_the_list_it_measures(app_factory):
    """scroll_frac must move the list, by identity, not just move something.

    Measured with the confirmation bar up, the list's semantics node reports overflowY hidden while carrying
    scrollHeight 1369 against clientHeight 705, and the only element in the page the DOM calls auto or scroll
    is the caption textarea. A helper that selects by computed overflow therefore has a scroller to move that
    is not the list: the position of the list is what says whether the user's view moved.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    _wait_for_list(a)
    _empty_time_and_wheel_to_the_end(a)
    _raise_bar(a)
    box = _list_node(a)
    assert box and box["top"] > 0, f"the list is not scrolled, so there is nothing to move: {box}"
    a.page.mouse.move(720, 400)
    for _ in range(6):
        a.page.mouse.wheel(0, -800)
        a.page.wait_for_timeout(150)
    a.settled()
    up = _list_node(a)
    assert up and up["top"] < box["top"] - 100, f"the wheel did not move the list under the bar: {box} -> {up}"
    a.scroll_frac(1.0)
    moved = a.wait_until(lambda: (_list_node(a) or {}).get("top", 0) >= box["top"] - 4, timeout=5)
    now = _list_node(a)
    assert moved, (
        f"scroll_frac did not move the list: it was taken to {up['top']} and the list is at "
        f"{(now or {}).get('top')}, its end is {box['top']}. Same box {now and (now['x'], now['y'], now['w'], now['h'])}")


class _Replay:
    """A page whose offset follows a recorded trace, so the wait's rule can be run on the numbers the app
    actually produced instead of on a guess at them."""

    def __init__(self, trace):
        self.t = 0.0
        self.trace = trace          # [(seconds, offset), ...] in order
        self.page = self

    def now(self):
        return self.t

    def evaluate(self, _fn):
        offset = self.trace[0][1]
        for at, value in self.trace:
            if self.t >= at:
                offset = value
        return [offset, 2000, 800]

    def wait_for_timeout(self, ms):
        self.t += ms / 1000.0


# The trace from the probe runs that clamped: 664, clamped to 614 at 0.03s, held to 3.70s, back at 3.75s.
_CLAMPED = [(0.0, 664), (0.03, 614), (3.70, 664)]
_NEVER_BACK = [(0.0, 664), (0.03, 614)]


def test_the_wait_does_not_return_a_clamped_offset():
    """The rule, run on the recorded trace. restore=0.0 is the predicate this replaced: accept the first
    value seen twice. It returns the clamped 614, which is the assertion failure that cost the night."""
    old = _Replay(_CLAMPED)
    assert _offset_settled(old, 664, restore=0.0, clock=old.now) == 614
    new = _Replay(_CLAMPED)
    assert _offset_settled(new, 664, clock=new.now) == 664


def test_the_wait_still_fails_a_page_that_never_comes_back():
    stuck = _Replay(_NEVER_BACK)
    assert _offset_settled(stuck, 664, clock=stuck.now) == 614
