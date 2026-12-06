"""The schedule wording, seen at 360 rather than read out of the widget tree.

tests/test_ui.py proves the strings exist. Every text defect this app has had was a rendering one: a
banner too tall, a caption floor, a paragraph whose bidi ran the wrong way. So this boots the real app in
Chrome at the width where a row subtitle has the least room, presses Schedule on a platform with no
account, and measures what a person would read:

* the snackbar's sentence is on the screen, and the frame is kept so the words can be looked at;
* the queue row's subtitle (date, dot, kind) ends inside its own box, with room to spare before the
  trailing control, and the row does not carry the long sentence the snackbar says.

The last one is not hypothetical: the first version of this check found the row's subtitle running under
the cancel button and off the 360px screen edge, which is why the row has a word of its own.
"""
import json
import os

from .harness import seed_project
from .test_publish_edges import _lum, _rows, _settled_frame_and_nodes
from .test_publish_fold import page_bg

W = 360
WHEN = "2030-01-02 09:30"
KIND = "reminder to export and post by hand"      # what the snackbar says when he presses Schedule
ROW_KIND = "reminder"                             # the word the row has room for
SHOT = "/downloads/schedule_words_360.png"
QUEUE_SHOT = "/downloads/schedule_words_queue_360.png"
LEADING = 48          # the row's leading clock icon
TRAILING = 56         # the row's trailing cancel control
ROOM = 8              # the subtitle has to end at least this far inside its own box


def _schedule_node(nodes):
    """The Schedule button of a row that also offers Link account: a platform with no account."""
    buttons = [n for n in nodes if n["label"] in ("Schedule", "Link account") and n["w"] > 20]
    for row in _rows(buttons):
        labels = [n["label"] for n in row]
        if "Schedule" in labels and "Link account" in labels:
            return next(n for n in row if n["label"] == "Schedule")
    return None


def _box(n):
    return f"{n['label'][:40]!r} at {n['x']},{n['y']} {n['w']}x{n['h']}"


def _ink(px, x, y, bg):
    return abs(_lum(px[x, y][:3]) - _lum(bg)) > 0.08


def _bands(im, box, x0, x1, bg):
    """The ink bands of a box, read between two x bounds: the leading icon and the trailing control sit
    in the middle rows of the tile, so counting their ink leaves no blank line to split the two texts."""
    px = im.load()
    _, y0, _, y1 = [int(v) for v in box]
    out, cur = [], None
    for y in range(max(y0, 0), min(y1, im.height)):
        if any(_ink(px, x, y, bg) for x in range(max(int(x0), 0), min(int(x1), im.width))):
            cur = [y, y] if cur is None else [cur[0], y]
        elif cur is not None:
            out.append(tuple(cur)); cur = None
    if cur is not None:
        out.append(tuple(cur))
    return out


def _cols(im, band, x0, x1, bg):
    """The columns of one band that hold ink."""
    px = im.load()
    return [x for x in range(max(int(x0), 0), min(int(x1), im.width))
            if any(_ink(px, x, y, bg) for y in range(band[0], band[1] + 1))]


def _last_run_height(im, band, x0, x1, bg):
    """How tall the last mark on a line is. A separator dot is about 3px; a word is taller."""
    cols = _cols(im, band, x0, x1, bg)
    assert cols, f"no ink in band {band} between {x0} and {x1}"
    run = [cols[-1], cols[-1]]
    for x in reversed(cols[:-1]):
        if run[0] - x <= 2:
            run[0] = x
        else:
            break
    px = im.load()
    rows = [y for y in range(band[0], band[1] + 1)
            if any(_ink(px, x, y, bg) for x in range(run[0], run[1] + 1))]
    return run, (max(rows) - min(rows) + 1 if rows else 0)


def test_the_reminder_wording_is_on_the_screen_at_360_and_fits_its_row(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="Words project", with_video=True),
                    size={"width": W, "height": 800})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)

    _, nodes, _ = _settled_frame_and_nodes(a)
    when_field = next((n for n in nodes if n["label"].startswith("Publish at") and n["w"] > 40), None)
    assert when_field, f"no 'Publish at' field at {W}px; the screen says: {a.texts()[:500]}"
    a.type_into(when_field["x"] + when_field["w"] // 2, when_field["y"] + when_field["h"] // 2, WHEN)
    a.page.wait_for_timeout(400)

    node = None
    for f in (0.0, 0.15, 0.3, 0.45):
        a.scroll_frac(f)
        _, nodes, _ = _settled_frame_and_nodes(a)
        node = _schedule_node(nodes)
        if node:
            break
    assert node, f"no row offering Schedule and Link account at {W}px; the screen says: {a.texts()[:500]}"

    a.page.mouse.click(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)
    a.page.wait_for_timeout(900)
    assert a.wait_for_text(KIND, timeout=6), (
        f"the snackbar did not say {KIND!r}; the screen says: {a.texts()[:600]}")
    shot = a.shot(SHOT)

    a.click_label("Projects")
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the queue row was read"
    queue_shot = a.shot(QUEUE_SHOT)

    stored = json.load(open(os.path.join(a.home, "schedule.json"), encoding="utf-8"))[0]
    date = stored["when"].replace("T", " ")[:16]
    assert date == WHEN, f"the queue holds {stored['when']!r}, not the time that was typed"

    pieces = [n for n in nodes if n["label"] and (date in n["label"] or ROW_KIND in n["label"])]
    assert pieces, (f"the queue row is not on the screen at {W}px; every label was: "
                    f"{[n['label'] for n in nodes if n['label']][:40]}")
    assert any(ROW_KIND in n["label"] for n in pieces), (
        f"the queue row does not say {ROW_KIND!r}; its pieces are {[n['label'] for n in pieces]}")
    assert not any(KIND in n["label"] for n in pieces), (
        f"the queue row carries the snackbar's whole sentence, which is what overflowed it: "
        f"{[n['label'] for n in pieces]}")

    tile = max(pieces, key=lambda n: n["w"])
    left, right = tile["x"], tile["x"] + tile["w"]
    assert left >= -1 and right <= W + 1, f"the queue row runs past the {W}px screen: {_box(tile)}"

    bg = page_bg(im)
    bands = _bands(im, (left, tile["y"], right, tile["y"] + tile["h"]), left + LEADING,
                   right - TRAILING, bg)
    assert len(bands) >= 3, (
        f"the phone row shows {len(bands)} line(s) of ink between its icons, so project, platform and time "
        f"are not on lines of their own: {bands} in {_box(tile)}")
    # the text's own zone: after the leading icon, before the trailing control, which is where the title
    # went in the frame that made this test worth writing
    text_zone = (left + LEADING, right - TRAILING)
    readings = []
    for band in bands:
        cols = _cols(im, band, text_zone[0], text_zone[1], bg)
        assert cols, f"no ink in line {band} of {_box(tile)}"
        assert cols[-1] <= text_zone[1] - ROOM, (
            f"line {band} runs to {cols[-1]}px of the {text_zone[1]}px it has before the trailing control, "
            f"so it is clipped or running under the button: {_box(tile)}")
        readings.append(f"{band}: ink {cols[0]}..{cols[-1]}px")

    # the project card below the queue: its subtitle is the other place the app joins facts with a dot,
    # and a line that ends on the dot alone reads as a typo
    card = next((n for n in nodes if n["label"] and "16:9" in n["label"] and "Words project" in n["label"]), None)
    assert card, (f"no project card on the screen; labels were: "
                  f"{[n['label'] for n in nodes if n['label']][:40]}")
    card_zone = (card["x"] + 84, card["x"] + card["w"] - 48)      # after the poster, before the menu
    card_bands = _bands(im, (card["x"], card["y"], card["x"] + card["w"], card["y"] + card["h"]),
                        card_zone[0], card_zone[1], bg)
    assert card_bands, f"the project card shows no text: {_box(card)}"
    ends = [_last_run_height(im, band, card_zone[0], card_zone[1], bg) for band in card_bands]
    for band, (run, tall) in zip(card_bands, ends):
        assert tall > 4, (f"the project card's line {band} ends on a {tall}px mark at x={run[1]}, which is a "
                          f"separator dot left alone at the end of the line: {_box(card)}")

    print(f"\ncard lines {[(b, e[0][1], e[1]) for b, e in zip(card_bands, ends)]}; "
          f"row {_box(tile)}; {len(bands)} lines, {text_zone[1]}px of text before the trailing control; "
          + "; ".join(readings) + f"; frames {shot} and {queue_shot}")
