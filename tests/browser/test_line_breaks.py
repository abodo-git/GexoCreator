"""No line of text ends on a single word, on any screen, at any width.

The defect came back three times: the cover text, the idea warning, then a dialog title one commit
after the warning got its own test. That test covered one string on one screen, so the class survived
it. This one measures the rendered page for every text node at two widths.

The rules and the pixel measurement live in linecheck.py, and they are pinned by the fixtures below:
strings that must be caught, boxes that must not be, and the two node shapes that tell a text node
from a container. A heuristic that is not held to named cases drifts; these cases are the threshold.
Every case below is a shape this app really rendered: the two caught strings are the cover text and
the dialog title as they broke, and the containers are the Settings body at 1440.
"""
import io

import pytest
from PIL import Image

from .harness import seed_project
from .linecheck import band, bands_in_image, ends_on_one_word, is_text_node

WIDTHS = ((360, 800), (1440, 900))

# name, label, bands, expected
FIXTURES = [
    ("warning that split its last word off", "Type your idea first, e.g. 3 tips for saving money.",
     [band(0, 14, 5), band(20, 34, 1)], True),
    ("dialog title that split its last word off", "Could not open it here",
     [band(0, 18, 4), band(24, 42, 1)], True),
    ("nav tab: icon above a one-word label", "Projects",
     [band(0, 20, 1), band(26, 40, 1)], False),
    ("field: floating label above its hint", "One line is enough, e.g. 3 tips for saving money.",
     [band(0, 14, 8), band(40, 54, 6)], False),
    ("a paragraph of two full lines", "a full line of text that wraps here",
     [band(0, 14, 6), band(20, 34, 5)], False),
    ("a single line", "Publish at", [band(0, 14, 2)], False),
    # Not a false positive of the rules, and not text either: the Settings body node at 1440, measured.
    # It has no aria-label, its textContent is two buttons joined with no separator, and its eight bands
    # are rows of the layout. The rules alone call this one word, which is why is_text_node exists.
    ("settings body: two buttons joined by a container", "SaveTest key",
     [band(0, 48, 1), band(64, 112, 1), band(128, 160, 4), band(176, 224, 1),
      band(240, 288, 1), band(304, 352, 1), band(368, 416, 1), band(432, 480, 1)], True),
]

# The node shapes, all measured: a container has text-carrying children, a text node has none. Whether
# the string arrives as an aria-label (the nav tabs) or as textContent (the empty-idea warning) makes no
# difference, which is the point: the first version of this filter looked at aria-label and threw away
# the warning the whole test exists for.
NODE_CASES = [
    ("settings body, two buttons joined", {"leaf": False, "label": "SaveTest key"}, False),
    ("the page root", {"leaf": False, "label": "GexoCreatorSaveTest key"}, False),
    ("the empty-idea warning", {"leaf": True, "aria": "",
                                "label": "Type your idea first, e.g. 3 tips for saving money."}, True),
    ("the Projects tab", {"leaf": True, "aria": "Projects", "label": "Projects"}, True),
]


@pytest.mark.parametrize("name,node,expected", NODE_CASES, ids=[c[0] for c in NODE_CASES])
def test_a_container_is_not_a_text_node(name, node, expected):
    assert is_text_node(node) is expected


@pytest.mark.parametrize("name,label,bands,expected", FIXTURES, ids=[f[0] for f in FIXTURES])
def test_the_detector_gets_the_named_cases_right(name, label, bands, expected):
    assert ends_on_one_word(label, bands) is expected


def _text_nodes(a):
    return [n for n in a.nodes() if is_text_node(n) and n["w"] > 20 and n["h"] > 10]


def _measure(a, tag, w):
    """One screenshot, every text node's ink, and the labels that end on a single word."""
    im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
    px = im.load()
    measured, problems = 0, []
    for n in _text_nodes(a):
        x0, y0 = max(n["x"], 0), max(n["y"], 0)
        x1, y1 = min(n["x"] + n["w"], im.width), min(n["y"] + n["h"], im.height)
        if x1 - x0 < 20 or y1 - y0 < 10:
            continue
        measured += 1
        if ends_on_one_word(n["label"], bands_in_image(px, x0, y0, x1, y1)):
            problems.append(f"{w}px {tag}: {n['label'][:44]!r} ends its last line on one word")
    print(f"{w}px {tag}: {measured} text nodes measured")
    return measured, problems


@pytest.mark.parametrize("w,h", WIDTHS)
def test_no_line_ends_on_a_single_word(app_factory, w, h):
    a = app_factory(seed=lambda home: seed_project(home, title="Line break project", with_video=True),
                    size={"width": w, "height": h})
    problems, seen = [], []

    def look(tag):
        measured, found = _measure(a, tag, w)
        seen.append((tag, measured))
        problems.extend(found)

    look("Projects")
    a.click_label("Line break project")
    # the screen that is then measured: wait for the label only the Publish screen carries
    assert a.wait_for_text("Publish at", timeout=15), f"the Publish screen never opened: {a.texts()[:400]}"
    look("Publish")
    a.click_label("New project", exact=True)
    assert a.wait_for_text("One line is enough", timeout=15), f"the new-project form never opened: {a.texts()[:400]}"
    look("New project")
    # The string that broke first time round, measured live instead of only as a fixture: an empty idea
    # and Generate puts the warning on the screen.
    a.click_label("Generate video")
    # the warning is the thing measured and asserted below, so it is also the wait
    assert a.wait_for_text("Type your idea first", timeout=20), f"the empty-idea warning never appeared: {a.texts()[:400]}"
    look("New project, empty idea")
    assert any("Type your idea" in n["label"] for n in _text_nodes(a)), (
        f"{w}px: the empty-idea warning is not on the screen, so this sweep did not measure the string "
        "that broke the first time")
    a.click_label("Settings", exact=True)
    assert a.wait_for_text("Save", timeout=15), f"the Settings screen never opened: {a.texts()[:400]}"
    look("Settings")

    assert not problems, "a line ends on a single word:\n" + "\n".join(problems)
    # A sweep that measured almost no text would pass this test by seeing nothing.
    total = sum(c for _, c in seen)
    assert total >= 20, f"{w}px measured only {total} text nodes across {seen}"
