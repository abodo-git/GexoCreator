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

2026-12-17: an assertion here broke that rule. It sampled the same node at 60hz THROUGH the bar's life and failed
whenever the offset read short of where it started - and the node reads 614 from the press onward and sometimes
never returns: 219 frames over 3.67s in one run, 608 frames over 10.2s in another, while the pixels of the list
were identical frame for frame. The "held for 3.67s" numbers in this repo's records came from that read. It is
gone; what is left asserts on pixels and on offsets read with no bar up.

The one-frame transient is real and is not gated, because a gate that fails half the time teaches people to
re-run it. Measured with the pixel sampler on the tree of 7499585, seven consecutive runs, 2026-12-17: four had
exactly one frame 50px out (three at 0.11-0.12s after the press, one at 3.78s, the drop) and three never moved.
The sampler was proved able to see a move before that number was believed: two ArrowUp presses with the bar up
put it 50px out on 36 of 36 frames.

What the transient is, measured the same day and reverted afterwards, so that nobody has to guess at it again:

* the bar's arrival clamps the list 50px, and the restore puts it back about a frame later. With the restore
  disabled at the press the list stayed 50px short for 27 to 28 frames in 3 of 3 runs - so that repair is
  load-bearing, not cosmetic, and the assertion at the end of this test is what keeps it in place. If that
  assertion is ever deleted as a "workaround", the page goes back to sitting 50px short for the bar's whole life.
* the flush is innocent: a bare page.update() every 400ms with nothing drawn moved the list 0 frames in 31.
* the bar's placement is not the cure: re-parented out of page.overlay into a Stack above the page, 2 of 4 runs
  still moved; as a permanent slot that is never inserted or removed, still moved.
* the ordering is not the cure either: issuing the restore before the flush instead of after it gave 1 of 3 at the
  press and 3 of 4 at both ends. These change which side of the frame the repair lands on, not whether it can.

One thing would remove the clamp, and it was measured on 2026-12-10: a fixed-extent ListView, 0 of 24 frames at
50px against 1 of 24. It costs the screen's scroll model - the rows viewport collapses to 241px of the ~705
available, because the header, caption box, time row and schedule box fill the rest of the column. That trade was
declined on 2026-12-17 for a one-frame relayout on a screen people scroll all day, so the transient stays recorded
here rather than fixed.

To re-measure the rate: run this file with -s and read the "worst shift" line it prints for every run - the count
of frames off zero is in that line. A run of seven is the sample size the numbers above came from.
"""
import io
import random
import time

import numpy as np
from PIL import Image

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

BAD = "Invalid time"
# The list's own region of a 1440x900 window: clear of the app title above and the navigation bar below, so a
# frame comparison measures the list and not the chrome around it.
LIST_BOX = (300, 0, 1150, 660)          # an empty time field: the press shows the bar and changes nothing else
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


# A tolerance for telling two states apart, NOT acceptable behaviour. Measured with the confirmation up, four
# runs in fifteen: the offset was clamped 50px short 0.027 to 0.040s after the bar appeared and held there,
# unmoving, until 3.696 to 3.787s, so a wait that returns the first value it sees twice returns the clamped one.
# The window exists only so this wait can say "still short" instead of "settled"; a page that stays short is a
# defect the assertion below is supposed to catch, not a case to wait out. The other eleven runs never dipped.
RESTORE_WINDOW = 4.5

# What a person would not notice, from the app's own healthy behaviour: the eleven runs that restored at all
# without the hold landed 0.002 to 0.007s after the text went. 0.25s is two orders above that and far below the
# 3.7s hold, so this fails the hold and cannot fail a healthy restore on noise.
RESTORE_BUDGET = 0.25


def _gray(png) -> np.ndarray:
    """A frame as a 2-D float array, from a path or from PNG bytes."""
    if isinstance(png, (bytes, bytearray)):
        image = Image.open(io.BytesIO(png))
    else:
        image = Image.open(png)
    return np.asarray(image.convert("L"), dtype=np.float32)


def _shift_of_arrays(baseline: np.ndarray, frame: np.ndarray, reach: int = 80):
    """How far the frame's content sits below the baseline's, and how decisive that is.

    A move is a shift, not a difference: antialiasing, a caret, a scrollbar appearing and a repaint all change
    pixels without the page moving, so an equality test spends tomorrow on a one-pixel argument. This returns
    (shift, gap): shift in pixels, positive meaning the frame's content is lower, and gap how much worse the
    nearest other alignment fits, which is what says the answer means anything.
    """
    h, w = frame.shape
    band = frame[reach:h - reach, :]
    scores = {}
    for shift in range(-reach, reach + 1):
        above = baseline[reach - shift:h - reach - shift, :]
        scores[shift] = float(np.mean(np.abs(band - above)))
    best = min(scores, key=lambda k: scores[k])
    others = [v for k, v in scores.items() if k != best]
    return best, (min(others) - scores[best]) if others else 0.0


def _best_vertical_shift(before_png: str, after_png: str, box, reach: int = 80):
    """The shift between two frames of the same region, by their files."""
    x0, y0, x1, y1 = box
    baseline = _gray(before_png)[y0:y1, x0:x1]
    frame = _gray(after_png)[y0:y1, x0:x1]
    assert baseline.shape == frame.shape, f"the two frames are not the same size: {baseline.shape} and {frame.shape}"
    return _shift_of_arrays(baseline, frame, reach)


def _sample_shifts(a, baseline: np.ndarray, box, text: str, every: float = 0.05, grace: float = 0.8,
                   timeout: float = 12.0, reach: int = 80, cap: int = 90, check_every: int = 4):
    """Frames taken for as long as the confirmation is on screen and past its removal, each compared against
    the frame taken before it.

    A page that moves and comes back has still moved, and the repairs measured on this app take 59 to 91ms,
    which is four to six frames at 60hz. The restore runs at drop time, four seconds in, so the sampling has
    to reach the drop and go past it: it stops only once the bar's text has been gone for `grace` seconds, or
    at the timeout, and every frame in between is a moment the claim is asserted at.

    Returns (frames, seconds_covered, seen_the_drop) where each frame is a (shift, gap) pair.
    """
    x0, y0, x1, y1 = box
    clip = {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}
    start = time.time()
    end = start + timeout
    gone_at = None
    seen = []
    extents = []
    while time.time() < end and len(seen) < cap:
        png = a.page.screenshot(clip=clip)
        shift, gap = _shift_of_arrays(baseline, _gray(png), reach)
        seen.append((round(time.time() - start, 2), shift, gap))
        if shift:
            # keep the frame that moved: a shift seen once in a run is worth more as a picture than as a count
            try:
                with open(f"/downloads/snackbar_moved_{shift}px_frame{len(seen)}.png", "wb") as fh:
                    fh.write(png)
            except OSError:
                pass
        # reading the screen is a DOM walk of every semantics node, so it is done every fourth frame rather
        # than every frame: the instrument must not be the load that changes what it measures
        if len(seen) % check_every == 0 or len(seen) == 1:
            got = a.page.evaluate(SCROLLER)
            if got is not None:
                extents.append((round(time.time() - start, 2), [int(v) for v in got]))
            if a.has_text(text):
                gone_at = None
            elif gone_at is None:
                gone_at = time.time()
            elif time.time() - gone_at >= grace:
                break
        a.page.wait_for_timeout(int(every * 1000))
    return seen, extents, round(time.time() - start, 2), gone_at is not None


def _offset_settled(a, before: int, quiet: float = 0.4, restore: float = RESTORE_WINDOW,
                    timeout: float = 9.0, clock=time.time, step: float = 0.02):
    """The offset once the page has stopped moving, and how long it took to come back.

    Still is not settled, and neither is short. A clamped offset holds still for 3.7s before anything restores
    it, so this waits for the value it expects back: anything at or above `before` is settled as soon as it
    holds, and anything below it is a clamped value, polled on a short step until either it comes back or the
    tolerance window passes. Past the window the clamped value is returned so the comparison still fails.

    Returns (offset, seconds). Seconds is how long the offset was short after the text went, or None when it
    was never seen short - there is then nothing to time, and the healthy case is 0.002 to 0.007s.
    """
    start = clock()
    end = start + timeout
    last = None
    short = False
    back_after = None
    while clock() < end:
        got = a.page.evaluate(SCROLLER)
        if got is not None:
            now = int(got[0])
            if now < before:
                short = True
            elif short and back_after is None:
                back_after = clock() - start
            if last is not None and now == last:
                if now >= before:
                    return now, back_after
                if clock() - start >= restore:
                    return now, None
            last = now
        a.page.wait_for_timeout(int((quiet if now >= before else step) * 1000)) \
            if got is not None else a.page.wait_for_timeout(int(step * 1000))
    return _offset(a), back_after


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
    at_end_frame = a.shot("/downloads/snackbar_at_end.png",
                          proves="the list at its end before any confirmation, the frame the next one is "
                                 "compared against")

    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and n["y"] > 600), None)
    assert sched, "no Schedule button near the bottom of the list"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")
    # The scroll node was sampled here at 60hz and an assertion was made from it. That assertion is gone: the
    # node stops describing the list from the press onward (2026-12-17, below), so it was measuring itself.
    baseline = _gray(at_end_frame)[LIST_BOX[1]:LIST_BOX[3], LIST_BOX[0]:LIST_BOX[2]]
    during, extents, covered, saw_drop = _sample_shifts(a, baseline, LIST_BOX, BAD)
    shot = a.shot("/downloads/snackbar_scroll_1440.png",
                  proves="the confirmation is on screen and the platform list behind it has not moved")
    assert a.wait_for_text_gone(BAD, timeout=8), (
        "the confirmation was still on screen, so its effect on the page was not over")

    left_at, back_after = _offset_settled(a, before)
    after_frame = a.shot(f"/downloads/snackbar_after_{left_at}.png",
                         proves="the same list once the confirmation has gone, compared pixel for pixel "
                                "against the frame taken before it")
    shift, margin = _best_vertical_shift(at_end_frame, after_frame, LIST_BOX)
    if not saw_drop:
        # the instrument, not the product: the sampling costs the same page it is watching, and on a busy box
        # the bar can outlive the sampling budget. Say so, and let the end-state comparison below carry the
        # claim - a test that fails because its instrument ran out of time teaches the next person nothing.
        print(f"\nthe sampling covered {covered}s without seeing the bar go, so the drop moment was not "
              f"measured in this run; {len(during)} frames still checked against the frame before it")
    # Measured, not asserted: a one-frame transient is the thing the re-parenting has to beat, and a gate that
    # fails half the time is a gate people learn to re-run. The count is printed with every run.
    worst_during = max(abs(s) for _, s, _ in during)
    moved_during = sum(1 for _, s, _ in during if s)
    moved_at = [(t, s) for t, s, _ in during if s]
    extent_changes = []
    for (t, got) in extents:
        if not extent_changes or extent_changes[-1][1] != got:
            extent_changes.append((t, got))
    assert shift == 0, (
        f"the page the user was reading moved: the list's content sits {shift}px lower in the frame taken "
        f"after the confirmation than in the frame taken before it, and a move that lands and stays is the "
        f"whole complaint. Frames: {at_end_frame} before, {after_frame} after; the scroll offset read "
        f"{before} before and {left_at} after")

    a.wheel_bottom()
    a.settled()
    again = _offset(a)
    end_check_frame = a.shot(f"/downloads/snackbar_at_end_check_{again}.png",
                             proves="the same list after an explicit scroll to its end, which is where the "
                                    "frame above has to already be")
    at_end_shift, at_end_gap = _best_vertical_shift(after_frame, end_check_frame, LIST_BOX)
    assert at_end_shift == 0, (
        f"the page was not at its end when the confirmation left it: an explicit scroll to the bottom moved it "
        f"{at_end_shift}px, so the frames the other assertions compared were never the end of the list, and "
        f"their agreement said nothing about the place this test is named for. Frames {after_frame} and "
        f"{end_check_frame}; the scroll offset read {again} after that scroll")
    print(f"\nthe page did not move: best shift 0px, the nearest other alignment fits {margin:.2f} worse. "
          f"{len(during)} frames over {covered}s through the bar's life and past its removal, "
          f"worst shift {worst_during}px at {moved_at}, "
          f"{moved_during} of them off zero. Diagnostics, not assertions: scrollTop {before} before, "
          f"{left_at} after, {again} reachable again, restore {back_after}; an explicit scroll to the end "
          f"moved it {at_end_shift}px (nearest other alignment {at_end_gap:.2f} worse). "
          f"Frames {at_end_frame}, {after_frame}; {shot}")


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

    left_at, _ = _offset_settled(a, mine)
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
    left_at, _ = _offset_settled(a, chosen)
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
    assert _offset_settled(old, 664, restore=0.0, clock=old.now)[0] == 614
    new = _Replay(_CLAMPED)
    offset, back_after = _offset_settled(new, 664, clock=new.now)
    assert offset == 664
    assert back_after is not None and back_after > RESTORE_BUDGET, (
        "the recorded trace is the hold this test has to fail on, and the restore it timed was "
        f"{back_after}")


def test_the_wait_still_fails_a_page_that_never_comes_back():
    stuck = _Replay(_NEVER_BACK)
    assert _offset_settled(stuck, 664, clock=stuck.now)[0] == 614


def test_the_shift_instrument_finds_a_move_and_ignores_a_repaint(tmp_path):
    """The instrument has to be able to fail on a move, or it is not a check. Random noise makes the
    alignment unambiguous: a picture shifted 50px down must read 50, and the same picture with one pixel
    changed must read 0."""
    base = Image.new("L", (300, 400))
    rnd = random.Random(7)
    base.putdata([rnd.randrange(256) for _ in range(300 * 400)])
    base.save(tmp_path / "base.png")

    moved = Image.new("L", (300, 400))
    moved.paste(base.crop((0, 0, 300, 350)), (0, 50))
    moved.save(tmp_path / "moved.png")
    shift, margin = _best_vertical_shift(str(tmp_path / "base.png"), str(tmp_path / "moved.png"),
                                         (0, 0, 300, 400), reach=80)
    assert shift == 50, f"a 50px move read as {shift}px, margin {margin}"

    repainted = base.copy()
    for x in range(20, 30):
        repainted.putpixel((x, 30), 255)
    repainted.save(tmp_path / "repainted.png")
    shift0, _ = _best_vertical_shift(str(tmp_path / "base.png"), str(tmp_path / "repainted.png"),
                                     (0, 0, 300, 400), reach=80)
    assert shift0 == 0, f"a repaint with no move read as a {shift0}px move"
