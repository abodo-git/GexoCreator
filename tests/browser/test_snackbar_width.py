"""The confirmation message: a message at 360, a message at 1440, never a stripe across the window.

The bar is the app's own snackbar (snack(), gexocreator/ui/app.py), lifted above the navigation bar so a
message never hides the tab icons. Its side margin used to be a fixed 12 at every width, so at 1440 a
one-line confirmation stretched to 1414px and read as an alert bar: the eye had to find the sentence
inside a stripe. It is capped at 560 and centred now.

Two tests, because a cap is easy to apply to the wrong node. The first holds the cap at 1440. The second
holds that the phone layout is untouched - a max width that leaks into the narrow case would shrink the
360 bar silently, and no frame at 1440 would show it.

Both measure the bar from two frames rather than one. The bar floats over the page, so a pale row behind
it would join it into a single bright band and the measurement would be of the page, not the message. The
difference between the frame taken when the message appears and the frame taken after it has gone is the
bar itself, which also proves that what was measured is the transient message and not a layout element
that happens to be pale.
"""
from PIL import Image

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes
from .test_schedule_words import KIND, WHEN, _schedule_node

CAP = 560          # the widest the confirmation may be at a desktop width
MARGIN = 12        # the side margin the bar keeps at a phone width


def _nav_top(px, w, h):
    """The first row of the navigation bar, found from the bottom.

    The navigation bar is one flat colour, and it is not always darker than the body: it reads 32 against a
    body of 18 here, and a threshold on "dark" walked straight past it. So the bottom row is taken as the
    reference and the first row that differs from it is the top of the bar - which holds whatever the two
    colours are, and does not depend on the page being dimmed by a dialog, which is what made an earlier
    version of this helper agree with itself.
    """
    def row_value(y):
        col = sorted(sum(px[x, y]) / 3 for x in range(0, w, 8))
        return col[len(col) // 2]

    base = row_value(h - 1)
    for y in range(h - 2, 0, -1):
        if abs(row_value(y) - base) > 6:
            return y + 1
    return h


def _bar(now_shot, later_shot):
    """The confirmation from the pair of frames: (x0, x1, y0, y1, nav_top, (w, h)).

    A row belongs to the bar when at least 200 of its columns changed between the two frames - the bar is
    wide, a sentence or an icon is narrow. The lowest such band wins, because the bar is lifted to sit just
    above the navigation bar.
    """
    now = Image.open(now_shot).convert("RGB")
    later = Image.open(later_shot).convert("RGB")
    w, h = now.size
    assert later.size == now.size, f"the two frames are different sizes: {now.size} and {later.size}"
    pn, pl = now.load(), later.load()
    nav = _nav_top(pn, w, h)
    bands, cur = [], None
    for y in range(0, nav):
        changed = [x for x in range(w) if abs(sum(pn[x, y]) - sum(pl[x, y])) > 40]
        if len(changed) >= 200:
            cur = [y, y, changed[0], changed[-1]] if cur is None else \
                [cur[0], y, min(cur[2], changed[0]), max(cur[3], changed[-1])]
        elif cur is not None:
            bands.append(cur)
            cur = None
    if cur is not None:
        bands.append(cur)
    assert bands, (f"nothing changed above the navigation bar between {now_shot} and {later_shot}: the "
                   f"confirmation was not captured, or it is not the thing that was measured")
    y0, y1, x0, x1 = max(bands, key=lambda b: b[1])
    return x0, x1, y0, y1, nav, (w, h)


def _press_schedule(a):
    """Type a publish time, scroll until a platform row with no account is reachable, press Schedule."""
    _, nodes, _ = _settled_frame_and_nodes(a)
    field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert field, f"no 'Publish at' field; the screen says: {a.texts()[:500]}"
    a.type_into(field["x"] + field["w"] // 2, field["y"] + field["h"] // 2, WHEN)
    a.page.wait_for_timeout(400)
    node = None
    for f in (0.0, 0.15, 0.3, 0.45):
        a.scroll_frac(f)
        _, nodes, _ = _settled_frame_and_nodes(a)
        node = _schedule_node(nodes)
        if node:
            break
    assert node, f"no row offering Schedule and Link account; the screen says: {a.texts()[:500]}"
    a.page.mouse.click(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)


def _two_frames(a, now_path, later_path, proves):
    """The frame with the message up, and the frame after it has gone."""
    assert a.wait_for_text(KIND, timeout=6), (
        f"the confirmation did not say {KIND!r}; the screen says: {a.texts()[:600]}")
    now = a.shot(now_path, proves=proves)
    deadline = 12
    while a.has_text(KIND) and deadline > 0:
        a.page.wait_for_timeout(500)
        deadline -= 0.5
    assert not a.has_text(KIND), (
        f"the confirmation was still on the screen {12}s after it appeared, so there is no second frame to "
        f"compare against and no proof that what was measured is transient")
    later = a.shot(later_path, proves=proves + " (the same screen after the message has gone)")
    return now, later


def test_the_confirmation_is_capped_and_centred_at_1440(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label("Words project")
    assert a.wait_for_text("Publish at", timeout=15), f"the Publish screen never opened: {a.texts()[:400]}"
    _press_schedule(a)
    now, later = _two_frames(
        a, "/downloads/snackbar_1440.png", "/downloads/snackbar_1440_after.png",
        "the confirmation is at most 560 wide, centred, and clear of the navigation bar")

    x0, x1, y0, y1, nav, (w, h) = _bar(now, later)
    width = x1 - x0 + 1
    assert width <= CAP, (
        f"the confirmation is {width}px wide in a {w}px window, past the {CAP}px cap: a one-line message "
        f"that wide reads as an alert bar rather than a message; frames {now} and {later}")
    assert width >= CAP - 20, (
        f"the confirmation is {width}px wide, short of the {CAP}px cap, so the cap is being applied to the "
        f"wrong node or to a narrower box than the bar; frames {now} and {later}")
    assert abs(x0 - (w - width) / 2) <= 2, (
        f"the confirmation runs x={x0}..{x1} in a {w}px window, so it is not centred: a centred {width}px "
        f"bar starts at {(w - width) // 2}; frames {now} and {later}")
    assert y1 < nav, (
        f"the confirmation's bottom edge is at y={y1} and the navigation bar starts at y={nav}, so the "
        f"message is on the tab icons; frames {now} and {later}")
    print(f"\n1440 confirmation: x={x0}..{x1} ({width}px) y={y0}..{y1}, nav top {nav}; frames {now}, {later}")


def test_the_phone_bar_is_still_full_width_at_360(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    size={"width": 360, "height": 800})
    a.click_label("Words project")
    assert a.wait_for_text("Publish at", timeout=15), f"the Publish screen never opened: {a.texts()[:400]}"
    _press_schedule(a)
    now, later = _two_frames(
        a, "/downloads/snackbar_360.png", "/downloads/snackbar_360_after.png",
        "the confirmation still spans the phone screen minus its 12px margins")

    x0, x1, y0, y1, nav, (w, h) = _bar(now, later)
    width = x1 - x0 + 1
    assert abs(width - (w - 2 * MARGIN)) <= 4, (
        f"the confirmation is {width}px wide in a {w}px window; at a phone width it has to stay the window "
        f"minus its {MARGIN}px margins ({w - 2 * MARGIN}px). The desktop cap has leaked into the narrow "
        f"case; frames {now} and {later}")
    assert x0 <= MARGIN + 2, (
        f"the confirmation starts at x={x0}, not at its {MARGIN}px margin; frames {now} and {later}")
    assert y1 < nav, (
        f"the confirmation's bottom edge is at y={y1} and the navigation bar starts at y={nav}; "
        f"frames {now} and {later}")
    print(f"\n360 confirmation: x={x0}..{x1} ({width}px) y={y0}..{y1}, nav top {nav}; frames {now}, {later}")
