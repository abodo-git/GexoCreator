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

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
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
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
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
    shot = a.shot(SHOT, proves="the confirmation sentence is on the screen, in the bar above the navigation bar")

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
AR_DATE, AR_TIME = WHEN.split(" ")          # the two halves the Arabic form asks for


def _when_boxes(nodes):
    """The two input boxes of the publish-at row, left to right, found inside the group that carries the
    label. Both boxes have no accessible name of their own, so they are found by where they sit: the two
    nameless boxes inside the labelled group, side by side."""
    grp = next((n for n in nodes if n["role"] == "group" and n["label"] == AR["when"] and n["w"] > 200), None)
    assert grp, f"no {AR['when']!r} group; the screen says: {[n['label'] for n in nodes if n['label']][:40]}"
    inner = [n for n in nodes if not n["label"] and n["w"] > 60 and n["h"] >= 30
             and grp["y"] - 2 <= n["y"] <= grp["y"] + grp["h"]
             and grp["x"] - 2 <= n["x"] <= grp["x"] + grp["w"]]
    assert len(inner) == 2, f"expected two fields in {_box(grp)}, saw {[_box(n) for n in inner]}"
    inner.sort(key=lambda n: n["x"])
    return inner[0], inner[1]


def _replace_field(a, node, text):
    """Replace a field's value the way a person editing it would: click it, empty it, type over.

    No readback here. The pixels are the check: a value that never arrived leaves an empty box, and the
    test reads the box and says so. Flutter keeps several hidden inputs for the fields on a page, so a
    DOM read would be reading whichever one came first rather than the one that was clicked.
    """
    a.page.mouse.click(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)
    a.page.wait_for_timeout(600)
    a.page.keyboard.press("End")
    for _ in range(24):
        a.page.keyboard.press("Backspace")
    a.page.keyboard.type(text, delay=25)
    a.page.wait_for_timeout(400)


def _clear_field(a, node):
    """Empty a box the way a person would: click it, go to the end, delete what is there."""
    a.page.mouse.click(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)
    a.page.wait_for_timeout(600)
    a.page.keyboard.press("End")
    for _ in range(24):
        a.page.keyboard.press("Backspace")
    a.page.wait_for_timeout(400)


def _fill_arabic_when(a, nodes):
    """Type the date into the right-hand box and the time into the left one. Returns the two boxes."""
    left, right = _when_boxes(nodes)
    _replace_field(a, right, AR_DATE)
    _replace_field(a, left, AR_TIME)
    return left, right


def test_the_arabic_phone_row_keeps_its_order_and_its_date(app_factory):
    """The stacked row puts a date into right-to-left flow, which is the same reorder that once turned an
    aside name and its suffix inside out. Three things are read here: the lines keep their order top to
    bottom, the date is the isolated left-to-right string it should be, and every line still clears the
    cancel button."""
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": W, "height": 800})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)

    _, nodes, _ = _settled_frame_and_nodes(a)
    _fill_arabic_when(a, nodes)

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
    said = a.shot("/downloads/schedule_words_ar_360.png", proves="the Arabic confirmation sentence is on the screen, in the bar above the navigation bar")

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
    # the Arabic row names the platform in Arabic: this line used to pin the English string, which is how a
    # label defect keeps a green test. Assert the translation, not whatever the code happens to hold.
    platform_at = next(i for i, x in enumerate(lines) if "قناة تيليجرام" in x)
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


def test_the_arabic_when_row_is_two_fields_and_each_holds_one_run(app_factory):
    """The single field drew "09:30 2030-01-02": each half was a correct left-to-right run, and only the
    space between them took the page's direction, so the two runs came out in the other order.

    Two fields remove the space. This reads it from pixels at 360: the boxes sit side by side, the
    right-hand box is the date's and is the wider of the two, each box holds one unbroken run of text, and
    the box does not move between the value it opened with and the value typed into it. Then the date is
    typed into the right-hand box and the time into the left, Schedule is pressed, and the screen has to
    answer with that date - the only reading of the row that can produce it.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": W, "height": 800})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)

    _, nodes, _ = _settled_frame_and_nodes(a)
    left, right = _when_boxes(nodes)
    assert right["w"] > left["w"], (
        f"the date box has to be the wider one before anything is typed: {_box(left)} {_box(right)}")

    # the empty boxes first: a hint only shows once a person has cleared the value, and a hint that sits
    # somewhere other than where the value will sit is a defect that the filled state hides
    _clear_field(a, right)
    _clear_field(a, left)
    lbl = next((n for n in nodes if n["label"] == AR["when"] and n["h"] < 30), None)
    assert lbl, "no label above the two fields"
    a.page.mouse.click(lbl["x"] + lbl["w"] // 2, lbl["y"] + lbl["h"] // 2)
    a.page.wait_for_timeout(500)
    im0, nodes0, moved0 = _settled_frame_and_nodes(a)
    assert not moved0, "the canvas was still moving when the empty boxes were read"
    left0, right0 = _when_boxes(nodes0)
    assert (left0["y"], left0["h"]) == (left["y"], left["h"]), (
        f"the time box changed size when it was emptied: {_box(left)} became {_box(left0)}")
    assert (right0["y"], right0["h"]) == (right["y"], right["h"]), (
        f"the date box changed size when it was emptied: {_box(right)} became {_box(right0)}")
    empty_shot = a.shot("/downloads/schedule_words_ar_fields_empty_360.png")
    bg0 = page_bg(im0)
    # what the hints say is Latin in both languages by design - they are the shape of the digits to type,
    # not interface copy - so this reads where they sit, not what they say
    hints = {}
    for name, n in (("time", left0), ("date", right0)):
        x0, x1 = n["x"] + 6, n["x"] + n["w"] - 6
        bands = _bands(im0, (n["x"], n["y"] + 6, n["x"] + n["w"], n["y"] + n["h"] - 6), x0, x1, bg0)
        assert len(bands) == 1, f"the empty {name} box shows {len(bands)} lines: {bands}"
        cols = _cols(im0, bands[0], x0, x1, bg0)
        assert cols, f"the empty {name} box shows no hint at all: {_box(n)}"
        hints[name] = cols[-1]

    left, right = _fill_arabic_when(a, nodes0)

    # click the label above the boxes to take the focus out of the field: a blinking caret changes the
    # frame every half second, and a frame that never settles cannot be measured
    lbl = next((n for n in nodes if n["label"] == AR["when"] and n["h"] < 30), None)
    assert lbl, "no label above the two fields"
    a.page.mouse.click(lbl["x"] + lbl["w"] // 2, lbl["y"] + lbl["h"] // 2)
    a.page.wait_for_timeout(500)

    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the two fields were read"
    left2, right2 = _when_boxes(nodes)
    assert right2["x"] > left2["x"], f"the fields are not side by side: {_box(left2)} {_box(right2)}"
    assert abs(right2["y"] - left2["y"]) <= 2, f"the fields are not on one line: {_box(left2)} {_box(right2)}"
    assert (left2["y"], left2["h"]) == (left["y"], left["h"]), (
        f"the time box moved when it was typed into: {_box(left)} became {_box(left2)}")
    assert (right2["y"], right2["h"]) == (right["y"], right["h"]), (
        f"the date box moved when it was typed into: {_box(right)} became {_box(right2)}")
    assert right2["w"] > left2["w"], (
        f"the date box has to be the wider one: {_box(left2)} {_box(right2)}")
    shot = a.shot("/downloads/schedule_words_ar_fields_360.png")

    # What each box says, measured as ink. A gap between glyphs is not evidence of a space at this size:
    # the blank either side of a hyphen in the date is the same 3px as the blank either side of a space, so
    # a gap rule would pass the old defect and fail a good date. Width is the honest signal - ten
    # characters against five - and the schedule below is what proves which box was read as which.
    bg = page_bg(im)
    widths = {}
    for name, n in (("time", left2), ("date", right2)):
        x0, x1 = n["x"] + 6, n["x"] + n["w"] - 6
        bands = _bands(im, (n["x"], n["y"] + 6, n["x"] + n["w"], n["y"] + n["h"] - 6), x0, x1, bg)
        assert len(bands) == 1, f"the {name} box {_box(n)} shows {len(bands)} lines of text: {bands}"
        cols = _cols(im, bands[0], x0, x1, bg)
        assert cols, f"the {name} box {_box(n)} is empty"
        widths[name] = cols[-1] - cols[0] + 1
        # the hint has to sit where the value sits. Not at a fixed distance from the box's edge: the field
        # has its own inner padding, so the honest comparison is the hint against the value in the same box
        assert abs(hints[name] - cols[-1]) <= 4, (
            f"the {name} hint ends at {hints[name]}px but its value ends at {cols[-1]}px, so the hint does "
            f"not sit where the value does: {_box(n)}")
    assert widths["date"] > widths["time"] * 1.5, (
        f"the boxes do not hold a date and a time: ink is {widths}, so the right-hand box is not the "
        f"ten-character one")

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
        f"the Arabic snackbar did not say {AR['said']!r}, so the row was not read as a date and a time; "
        f"the screen says: {a.texts()[:600]}")
    assert a.has_text(AR_DATE), (
        f"the snackbar does not carry the date that was typed into the right-hand box: {a.texts()[:600]}")
    said = a.shot("/downloads/schedule_words_ar_fields_said_360.png", proves="the confirmation names the date typed into the right-hand field, in the bar above the navigation bar")
    print(f"\nArabic when row: {_box(left2)} | {_box(right2)}; ink {widths}; hints {hints}; "
          f"frames {empty_shot}, {shot} and {said}")


def test_the_arabic_queue_row_at_1440_keeps_its_date_whole(app_factory):
    """The wide Arabic row, which the phone tests never touch: one line, title and platform and date.

    The identifier rule is the thing to hold here. The date is LTR content inside RTL flow, so it has to be
    one isolated string whose first character is where the string starts, and it must not be split across a
    line break. At 1440 the row is wide enough that a split would be a layout choice rather than a shortage
    of room, which is exactly the case worth pinning.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": 1440, "height": 900})
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)
    _, nodes, _ = _settled_frame_and_nodes(a)
    _fill_arabic_when(a, nodes)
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
    assert a.wait_for_text(AR["said"], timeout=6), f"no Arabic snackbar; the screen says: {a.texts()[:600]}"

    a.click_label(AR["projects"])
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the wide Arabic row was read"
    shot = a.shot("/downloads/schedule_words_ar_wide_1440.png")

    tile = next((n for n in nodes if n["label"] and WHEN in n["label"]), None)
    assert tile, (f"no queue row carrying the date; labels were "
                  f"{[n['label'] for n in nodes if n['label']][:30]}")
    assert (tile["x"], tile["w"]) == (340, 760), (
        f"the wide Arabic row is at x={tile['x']} w={tile['w']}, not in the reading column 340/760")
    label = tile["label"]
    assert "\u2066" + WHEN + "\u2069" in label, (
        f"the date is not one isolated left-to-right string: {label!r}")
    lines = [x for x in label.split("\n") if x.strip()]
    assert not any(x.strip() in ("2030-01-02", "09:30", "2030-01-02 09:30") and x != "\u2066" + WHEN + "\u2069"
                   for x in lines), f"the date was split across lines: {lines}"
    print(f"\n1440 Arabic row: {label!r} in {tile['x']}/{tile['w']}; frame {shot}")
