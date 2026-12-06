"""Does a rendered line of text end on a single word?

Flet paints text on a canvas: the string lives in an element's aria-label and there are no DOM text
nodes anywhere (measured: every semantics node has zero, so a Range has nothing to span and
getClientRects returns nothing). The only thing left to measure is pixels, and a box can hold more
than one element's worth of them: a nav tab's box holds its icon above its label, a field's box holds
its floating label above its hint. Those two are what made the first version of this check cry wolf.

Three rules separate a paragraph from a stack, and the last two are heuristics, which is why they are
pinned by named fixtures in the test file rather than trusted on their own:

  - only a leaf node is a text node. Flutter puts the string in the element's aria-label when the text
    is its own, but a node that has no aria-label can still be real text: the empty-idea warning is one
    (measured at 360: 268x17, one line, no aria-label, its text in textContent). What separates text from
    a container is that a container has text-carrying children of its own, and its textContent is their
    labels joined with no separator. Measured at 1440 on Settings: the body node's textContent is
    'SaveTest key' (two buttons), its box is 1392x705 and it holds 8 bands whose last is one run, so the
    rules alone flag it. The leaf test is what stops it.
  - a label with no space in it cannot wrap, so it cannot end on a single word (exact);
  - bands inside one box are one paragraph only when the gap between consecutive bands is small
    against the band height; a bigger gap means separate elements stacked in one box.

Within a paragraph, the last band's ink splits into runs at the word gaps, and one run means one
word.
"""
WORD_GAP = 3          # pixels between words at 12-16px type; letters sit closer than this
STACK_RATIO = 0.6     # a gap wider than this many band heights is two elements, not two lines


def is_text_node(node):
    """Is this semantics node one piece of text, rather than a container that joined its children?

    Structural, not a proxy: a container has children that carry text of their own, a text node has
    none. Whether the string arrives as an aria-label or as textContent does not matter, because both
    kinds are real (the warning has no aria-label, the nav tabs have nothing else)."""
    return bool((node.get("label") or "").strip()) and node.get("leaf", True)


def band(top, bottom, runs):
    return {"top": top, "bottom": bottom, "h": max(bottom - top, 1), "runs": runs}


def one_paragraph(bands):
    for a, b in zip(bands, bands[1:]):
        if b["top"] - a["bottom"] > STACK_RATIO * min(a["h"], b["h"]):
            return False
    return True


def ends_on_one_word(label, bands):
    """True only when this box is one paragraph whose last line is a single word."""
    if len(bands) < 2:
        return False
    if " " not in (label or "").strip():
        return False
    if not one_paragraph(bands):
        return False
    return bands[-1]["runs"] == 1


def bands_in_image(px, x0, y0, x1, y1, ink=lambda p: sum(p) > 150):
    """The ink bands of one box, in the shape the rules above expect."""
    rows = []
    for y in range(y0, y1):
        rows.append(any(ink(px[x, y]) for x in range(x0, x1)))
    bands = []
    y = 0
    while y < len(rows):
        if rows[y]:
            start = y
            while y < len(rows) and rows[y]:
                y += 1
            bands.append((start, y))
        else:
            y += 1
    bands = [b for b in bands if b[1] - b[0] >= 4]
    out = []
    for start, end in bands:
        cols = [x for x in range(x0, x1) if any(ink(px[x, yy]) for yy in range(y0 + start, y0 + end))]
        if not cols:
            continue
        runs = 1
        for i in range(1, len(cols)):
            if cols[i] - cols[i - 1] > WORD_GAP:
                runs += 1
        out.append(band(start, end, runs))
    return out
