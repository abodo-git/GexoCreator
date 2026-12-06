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
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

BAD = "Invalid time"          # an empty time field: the press shows the bar and changes nothing else
SCROLLER = ("() => {const es = Array.from(document.querySelectorAll('*')).filter(e => {"
            "const s = getComputedStyle(e); return (s.overflowY === 'scroll' || s.overflowY === 'auto')"
            " && e.scrollHeight > e.clientHeight;});"
            "return es.length ? [es[0].scrollTop, es[0].scrollHeight, es[0].clientHeight] : null;}")


def _offset(a) -> int:
    """The scroll offset as it stands, without touching the scroll."""
    got = a.page.evaluate(SCROLLER)
    assert got, "no scrollable region on the page: the list did not render, so nothing was measured"
    return int(got[0])


def test_a_confirmation_does_not_move_the_page_it_confirms(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2)
    a.page.wait_for_timeout(400)
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.page.wait_for_timeout(300)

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
    a.page.wait_for_timeout(6000)
    assert not a.has_text(BAD), "the confirmation was still on screen, so its effect on the page was not over"

    left_at = _offset(a)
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
    a.page.wait_for_timeout(1500)
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2)
    a.page.wait_for_timeout(400)
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.page.wait_for_timeout(300)

    a.scroll_frac(0.45)
    a.page.wait_for_timeout(800)
    mine = _offset(a)
    assert mine > 0, f"the list did not scroll, so there is no mid-list position to protect: offset {mine}"

    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and 60 < n["y"] < 700), None)
    assert sched, f"no Schedule button on screen at offset {mine}; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")
    a.page.wait_for_timeout(6000)
    assert not a.has_text(BAD), "the confirmation was still on screen, so its effect on the page was not over"

    left_at = _offset(a)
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
    a.page.wait_for_timeout(400)
    a.page.keyboard.press("End")
    for _ in range(20):
        a.page.keyboard.press("Backspace")
    a.page.wait_for_timeout(300)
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
    a.page.wait_for_timeout(1500)
    _empty_time_and_wheel_to_the_end(a)
    _raise_bar(a)

    # a tap on the bar itself: it must be absorbed, so the publish view is still showing afterwards
    a.page.mouse.click(720, 798)          # inside the bar's rectangle, 776..819 by 440..999
    a.page.wait_for_timeout(1200)
    assert a.has_text(BAD) or a.has_text("Words project"), (
        f"a tap on the bar did nothing visible, which is what it should do, but the screen changed: "
        f"{a.texts()[:400]}")

    # a tap beside it, on the Settings tab, must land
    a.page.mouse.click(1260, 860)
    a.page.wait_for_timeout(1500)
    assert a.has_text("Setting"), (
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
    a.page.wait_for_timeout(1500)
    _empty_time_and_wheel_to_the_end(a)
    at_end = _offset(a)
    _raise_bar(a)

    a.page.mouse.move(720, 400)
    for _ in range(6):
        a.page.mouse.wheel(0, -800)
        a.page.wait_for_timeout(150)
    a.page.wait_for_timeout(1000)
    chosen = _offset(a)
    assert chosen < at_end - 100, (
        f"the wheel did not move the list while the confirmation was up: {at_end} -> {chosen}. The bar is a "
        f"container in the overlay, not a dialog, so it must not block the page underneath it")

    assert a.wait_for_text_gone(BAD, timeout=8), "the confirmation never went away"
    a.page.wait_for_timeout(2000)
    left_at = _offset(a)
    assert abs(left_at - chosen) <= 4, (
        f"the bar's removal pulled the user back: they scrolled to {chosen} while it was up and were left at "
        f"{left_at}, so the restore undid their own scroll instead of leaving it alone")
    print(f"\nscrolled under the bar to {chosen} from {at_end}, left at {left_at}")
