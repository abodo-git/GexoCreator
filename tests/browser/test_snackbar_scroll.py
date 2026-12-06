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


def test_the_page_does_not_scroll_underneath_the_confirmation(app_factory):
    """The case the second restore has to survive: a user scrolling while the confirmation is up.

    The bar closing is a second flush and clamps again, so the app restores a second time on dismiss. If that
    restore ran on "the list was at its end when the message was raised", a user who scrolled up during those
    four seconds would be pulled back to the end when the bar went - the yank the guard exists to prevent,
    four seconds late.

    Measured, and the answer is that the case cannot arise on this build: the confirmation is a dialog, and
    while it is up the page takes no wheel at all. Four wheel events with the pointer on the list leave the
    offset at 664, so there is no user position for the dismiss restore to overwrite. The code still checks
    the list is at its end before restoring, because that is one line and the platform's modal behaviour is
    not something this app should depend on.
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

    a.wheel_bottom()
    at_end = _offset(a)
    _, nodes, _ = _settled_frame_and_nodes(a)
    sched = next((n for n in nodes if n["label"] == "Schedule" and n["y"] > 600), None)
    assert sched, f"no Schedule button at the end of the list; the screen says: {a.texts()[:400]}"
    a.page.mouse.click(sched["x"] + sched["w"] // 2, sched["y"] + sched["h"] // 2)
    assert a.wait_for_text(BAD, timeout=6), (
        f"the confirmation never appeared, so nothing was measured; the screen says: {a.texts()[:400]}")

    a.page.mouse.move(720, 400)
    for _ in range(4):
        a.page.mouse.wheel(0, -400)
        a.page.wait_for_timeout(150)
    a.page.wait_for_timeout(400)
    under = _offset(a)
    assert under == at_end, (
        f"the page scrolled while the confirmation was up: {at_end} -> {under}. If that is real, the dismiss "
        f"restore must not undo it, and this test needs to become that assertion instead of this one")

    assert a.wait_for_text_gone(BAD, timeout=8), "the confirmation never went away, so its dismiss never ran"
    a.page.wait_for_timeout(1500)
    left_at = _offset(a)
    assert abs(left_at - at_end) <= 4, (
        f"after the bar went the list is at {left_at} instead of the end it was left at, {at_end}")
    print(f"\nno wheel reached the page under the bar ({at_end} -> {under}); after it went, {left_at}")
