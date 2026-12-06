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


def _icon_spans(im, tile, bg, widest=30):
    """The two icons at the ends of a row, found in the frame rather than assumed: the first and last runs
    of ink in it. In a right-to-left page they swap sides, and a fixed left/right margin silently measures
    the wrong thing there - which it did, until the Arabic row put text against the clock and the check
    called it an overflow. A run wider than an icon means text has merged into it, which is what a word
    running under the button looks like."""
    px = im.load()
    x0, y0 = int(tile["x"]), int(tile["y"])
    x1, y1 = x0 + int(tile["w"]), y0 + int(tile["h"])
    runs = []
    for x in range(x0, x1):
        if not any(_ink(px, x, y, bg) for y in range(y0, y1)):
            continue
        if runs and x - runs[-1][1] <= 2:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    assert len(runs) >= 3, f"the row shows {len(runs)} run(s) of ink, so its icons are missing: {runs}"
    for r in (runs[0], runs[-1]):
        assert r[1] - r[0] + 1 <= widest, (
            f"the row's end run spans {r[1] - r[0] + 1}px ({r}), too wide to be an icon: text has run into "
            f"it or under it: {_box(tile)}")
    return tuple(runs[0]), tuple(runs[-1])


def _text_zone(im, tile, bg):
    """Where the words of a row can be: between the two icons, found from the frame."""
    left, right = _icon_spans(im, tile, bg)
    return (left[1] + 3, right[0] - 3)


def _is_stranded_dot(run, tall) -> bool:
    """A dot on its own at the end of a line: small in both dimensions.

    Height alone would also flag a line that ends in a comma or a hyphen, and a check that fires on
    legitimate endings gets weakened the first time it is inconvenient."""
    return (run[1] - run[0] + 1) <= 3 and tall <= 4


def _last_mark(im, band, x0, x1, bg):
    """The last mark on a line: its column run and how tall it is.

    A separator dot is its own tiny run, 2x3px at this size, and it only stands alone because the app puts
    a space on either side of it. A comma, a hyphen or a letter is glued to the word before it, so its run
    is as tall as a letter. Both dimensions are read for that reason: height alone would also flag a line
    that legitimately ends in a comma."""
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


def test_the_stranded_dot_rule_reads_a_dot_and_a_comma_differently():
    """The permanent probe for the rule above: it must fire on a dot alone and never on a legitimate end."""
    assert _is_stranded_dot((180, 181), 3), "a 2x3 mark on its own is a separator dot"
    assert not _is_stranded_dot((139, 183), 15), "a word ending in a comma is not a stranded dot"
    assert not _is_stranded_dot((180, 181), 6), "a taller mark is a comma or a colon, not a dot"
    assert not _is_stranded_dot((190, 196), 2), "a wide flat mark is a hyphen, not a dot"


def test_the_reminder_wording_is_on_the_screen_at_360_and_fits_its_row(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="Words project,", with_video=True),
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
    text_zone = _text_zone(im, tile, bg)
    bands = _bands(im, (left, tile["y"], right, tile["y"] + tile["h"]), text_zone[0],
                   text_zone[1], bg)
    assert len(bands) >= 3, (
        f"the phone row shows {len(bands)} line(s) of ink between its icons, so project, platform and time "
        f"are not on lines of their own: {bands} in {_box(tile)}")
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
    marks = [_last_mark(im, band, card_zone[0], card_zone[1], bg) for band in card_bands]
    for band, (run, tall) in zip(card_bands, marks):
        wide = run[1] - run[0] + 1
        assert not _is_stranded_dot(run, tall), (
            f"the project card's line {band} ends on a {wide}x{tall}px mark at x={run[1]}: a separator dot "
            f"left alone at the end of the line, which reads as a typo. {_box(card)}")
    # the negative case, seeded above: the title ends in a comma, which is a legitimate line ending and
    # must not be read as a stranded dot
    comma_run, comma_tall = marks[0]
    assert comma_run[1] - comma_run[0] + 1 > 3, (
        f"the seeded comma at the end of the title was read as a lone mark ({comma_run}, {comma_tall}px), "
        f"so this rule would fire on legitimate line endings: {_box(card)}")

    print(f"\ncard marks {[(b, e[0], e[1]) for b, e in zip(card_bands, marks)]}; "
          f"row {_box(tile)}; {len(bands)} lines, {text_zone[1]}px of text before the trailing control; "
          + "; ".join(readings) + f"; frames {shot} and {queue_shot}")


AR = {"when": "وقت النشر", "schedule": "جدولة", "projects": "المشاريع",
      "kind": "تذكير", "said": "تذكير للتصدير والنشر يدويًا"}


def test_the_arabic_phone_row_keeps_its_order_and_its_date(app_factory):
    """The stacked row puts a date into right-to-left flow, which is the same reorder that once turned an
    aside name and its suffix inside out. Three things are read here: the lines keep their order top to
    bottom, the date is the isolated left-to-right string it should be, and every line still clears the
    cancel button."""
    a = app_factory(seed=lambda home: seed_project(home, title="Words project,", with_video=True),
                    lang="ar", size={"width": W, "height": 800})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)

    _, nodes, _ = _settled_frame_and_nodes(a)
    when_field = next((n for n in nodes if n["label"].startswith(AR["when"]) and n["w"] > 40), None)
    assert when_field, f"no {AR['when']!r} field; the screen says: {a.texts()[:500]}"
    a.type_into(when_field["x"] + when_field["w"] // 2, when_field["y"] + when_field["h"] // 2, WHEN)
    a.page.wait_for_timeout(400)

    node = None
    for f in (0.0, 0.15, 0.3, 0.45):
        a.scroll_frac(f)
        _, nodes, _ = _settled_frame_and_nodes(a)
        node = next((n for n in nodes if n["label"] == AR["schedule"] and n["w"] > 20), None)
        if node:
            break
    assert node, f"no {AR['schedule']!r} button; the screen says: {a.texts()[:500]}"
    a.page.mouse.click(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)
    a.page.wait_for_timeout(900)
    assert a.wait_for_text(AR["said"], timeout=6), (
        f"the Arabic snackbar did not say {AR['said']!r}; the screen says: {a.texts()[:600]}")
    said = a.shot("/downloads/schedule_words_ar_360.png")

    a.click_label(AR["projects"])
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic row was read"
    queue = a.shot("/downloads/schedule_words_ar_queue_360.png")

    tile = next((n for n in nodes if n["label"] and WHEN[:16] in n["label"] and AR["kind"] in n["label"]), None)
    assert tile, (f"the Arabic queue row is not on the screen; labels were: "
                  f"{[n['label'] for n in nodes if n['label']][:40]}")
    lines = [x for x in tile["label"].split("\n") if x.strip()]
    date_at = next(i for i, x in enumerate(lines) if WHEN[:16] in x)
    project_at = next(i for i, x in enumerate(lines) if "Words project" in x)
    platform_at = next(i for i, x in enumerate(lines) if "Telegram channel" in x)
    assert project_at < platform_at < date_at, (
        f"the Arabic row's lines are out of order: {lines}")
    date_line = lines[date_at]
    assert date_line == "\u2066" + WHEN + "\u2069", (
        f"the date is not the isolated left-to-right string: {date_line!r}")

    bg = page_bg(im)
    text_zone = _text_zone(im, tile, bg)
    bands = _bands(im, (tile["x"], tile["y"], tile["x"] + tile["w"], tile["y"] + tile["h"]),
                   text_zone[0], text_zone[1], bg)
    assert len(bands) >= 3, f"the Arabic phone row shows {len(bands)} lines: {bands} in {_box(tile)}"
    for band in bands:
        cols = _cols(im, band, text_zone[0], text_zone[1], bg)
        assert cols, f"no ink in line {band} of {_box(tile)}"
        assert cols[-1] <= text_zone[1] - ROOM, (
            f"line {band} reaches {cols[-1]}px of the {text_zone[1]}px before the trailing control: {_box(tile)}")
    print(f"\nArabic row lines {lines}; {len(bands)} bands, ink ends "
          f"{[max(_cols(im, b, text_zone[0], text_zone[1], bg)) for b in bands]} of {text_zone[1]}px; "
          f"frames {said} and {queue}")
