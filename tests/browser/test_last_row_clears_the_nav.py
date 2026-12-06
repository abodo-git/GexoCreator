"""The last platform row has to be reachable, not half-hidden under the navigation bar.

A row cut by the footer in a frame is only a defect if scrolling cannot bring it clear: if the scroll area
ends under the navigation bar, the last platform stays half-hidden at every window height and the buttons on
it cannot be pressed. This scrolls to the end, then reads the last row's bottom edge and its lowest ink
against the navigation bar's top edge, both from the frame.

The trailing space under the last row in the scroll content is load-bearing. Measured while planting this
check: with the footer made to overlay the body and left at its normal height, the row still cleared by 14px,
so it is that space and not the layout that keeps the row off the footer. Someone tidying a stray spacer out
of the content would remove the thing this check quietly relies on, and the 8px line is only a backstop.
"""
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _lum, _settled_frame_and_nodes

W, H = 1440, 900
GAP = 8               # the row has to end at least this far above the navigation bar
LAST = "Threads"


def _ink_bottom(im, box, bg):
    """The lowest row of the box that holds ink, so a clipped glyph is caught even when the box says it fits."""
    px = im.load()
    x0, y0 = int(box[0]), int(box[1])
    x1, y1 = x0 + int(box[2]), y0 + int(box[3])
    rows = [y for y in range(max(y0, 0), min(y1, im.height))
            if any(abs(_lum(px[x, y][:3]) - _lum(bg)) > 0.08 for x in range(max(x0, 0), min(x1, im.width)))]
    return max(rows) if rows else None


def test_the_last_platform_row_scrolls_clear_of_the_navigation_bar(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": W, "height": H})
    a.click_label("Words project")
    a.page.wait_for_timeout(1800)
    a.scroll_to_bottom()
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the last row was read"
    shot = a.shot("/downloads/last_row_clears_nav_1440.png")

    tabs = [n for n in nodes if n["role"] == "tab"]
    assert len(tabs) >= 4, f"the navigation bar is not in the tree: {[n['role'] for n in nodes][:20]}"
    nav_top = min(n["y"] for n in tabs)

    row = next((n for n in nodes if n["label"].startswith(LAST)), None)
    assert row, (f"the last row {LAST!r} is not in the tree after scrolling to the end; labels were "
                 f"{[n['label'] for n in nodes if n['label']][-12:]}")

    bottom = row["y"] + row["h"]
    assert bottom <= nav_top - GAP, (
        f"the {LAST} row ends at {bottom}px and the navigation bar starts at {nav_top}px, so the row is "
        f"{bottom - (nav_top - GAP)}px into the footer: it cannot be scrolled clear of it")

    from .test_publish_fold import page_bg
    ink = _ink_bottom(im, (row["x"], row["y"], row["w"], row["h"]), page_bg(im))
    assert ink is not None, f"the {LAST} row shows no ink at all: {row}"
    assert ink <= nav_top - GAP, (
        f"the {LAST} row's lowest ink is at {ink}px, inside the {nav_top}px navigation bar's edge: the row "
        f"is painted under the footer")
    print(f"\nlast row {LAST}: box ends {bottom}, ink ends {ink}, nav top {nav_top}, "
          f"gap {nav_top - bottom}px; frame {shot}")
