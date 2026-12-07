"""The content column at a desktop width.

760 is the reading measure - roughly the line length a caption should be read at - and it does not grow to
fill a window. What this guards is where that column sits and what it lines up with, which is the thing that
looked unfinished at 1440: the body was only as wide as its content, so the column sat at x=24 with 656px of
nothing beside it, and the platform rows were inset from the caption box above them by the ListTile's own
content padding - a name starting 15px right of the caption's edge and buttons stopping 24px short of its
right edge.
"""
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

W, H = 1440, 900
COL = 760
LEFT = (W - COL) // 2          # where a centred 760 column starts in a 1440 window


def test_the_column_is_centred_at_1440_and_the_rows_span_it_edge_to_edge(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": W, "height": H})
    a.click_label("Words project")
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the column was read"
    shot = a.shot("/downloads/wide_column_1440.png")

    cap = next((n for n in nodes if n["label"] == "Post caption"), None)
    assert cap, f"no caption field; labels were {[n['label'] for n in nodes if n['label']][:20]}"
    assert (cap["x"], cap["w"]) == (LEFT, COL), (
        f"the column is not centred: the caption box is at x={cap['x']} w={cap['w']}, and a centred {COL}px "
        f"column in a {W}px window starts at {LEFT}")

    row = next((n for n in nodes if n["label"].startswith("Telegram channel")), None)
    assert row, "no Telegram row"
    assert (row["x"], row["w"]) == (LEFT, COL), (
        f"the platform row does not span the column: it is at x={row['x']} w={row['w']}")

    btn = next((n for n in nodes if n["label"] == "Link account"), None)
    assert btn, "no Link account button"
    slack = (LEFT + COL) - (btn["x"] + btn["w"])
    assert slack <= 2, (
        f"the row's last button stops {slack}px short of the column's right edge at {LEFT + COL}, so the row "
        f"is a narrower block than the boxes above it: {btn}")

    # and the same edges in the other direction, so the row is not merely pushed right
    assert row["x"] == LEFT, f"the row starts at {row['x']}, not at the column's edge {LEFT}"
    print(f"\n1440: column x={cap['x']} w={cap['w']}, row x={row['x']} w={row['w']}, "
          f"last button ends {slack}px inside the right edge; frame {shot}")


def test_a_project_row_sits_in_the_same_centred_column(app_factory):
    """The projects list shares the reading measure.

    A project row stretched across the window - 1392px of it at 1440 - was the same unfinished look the
    project view had before its column was centred, and the two views have to agree on where the column is:
    a row whose title starts somewhere other than the caption box's left edge reads as a different app.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": W, "height": H})
    a.page.wait_for_timeout(2500)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the project row was read"
    shot = a.shot("/downloads/wide_projects_1440.png")

    row = next((n for n in nodes if n["label"].startswith("More")), None)
    assert row, f"no project row; labels were {[n['label'] for n in nodes if n['label']][:20]}"
    assert (row["x"], row["w"]) == (LEFT, COL), (
        f"the project row is at x={row['x']} w={row['w']}, not in the {COL}px column starting at {LEFT}")
    print(f"\n1440 projects: row x={row['x']} w={row['w']}; frame {shot}")


def test_the_new_project_form_starts_on_the_same_left_edge(app_factory):
    """The new-project form is the fourth view, and it has its own narrower measure.

    Its fields are 410px wide inside the reading column, so the thing to hold is where they start: at the
    column's left edge, not at the window's. At 1440 the form used to start at x=24 with the window's whole
    width behind it.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": W, "height": H})
    a.page.wait_for_timeout(2000)
    a.click_label("New project")
    a.page.wait_for_timeout(1500)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the form was read"
    shot = a.shot("/downloads/wide_new_project_1440.png")

    lang = next((n for n in nodes if n["label"].startswith("Content language")), None)
    assert lang, f"no content-language field; labels were {[n['label'] for n in nodes if n['label']][:20]}"
    assert lang["x"] == LEFT, (
        f"the form starts at x={lang['x']}, not on the column's left edge at {LEFT}")
    idea = next((n for n in nodes if n["label"].startswith("One line is enough") and n["w"] < 400), None)
    assert idea, "no idea field"
    assert idea["x"] == LEFT, f"the idea box starts at x={idea['x']}, not {LEFT}"
    # and the box's own edges, from the frame rather than from a number in a node: a row through a box's
    # vertical borders has exactly two inked columns, and they are the box's left and right edges. This is
    # the measurement that settles what a faint border makes hard to see - the hint line under the box ends
    # at 603 and can be taken for its right edge.
    from .test_publish_edges import _lum
    from .test_publish_fold import page_bg
    px = im.load()
    bg = sum(px[20, 300]) // 3
    edges = None
    for y in range(90, 200):
        cols = [x for x in range(im.width) if abs(sum(px[x, y]) // 3 - bg) > 3]
        if len(cols) == 2 and cols[1] - cols[0] > 300:
            edges = (cols[0], cols[1])
            break
    assert edges, f"no box outline found in the new-project form; frame {shot}"
    assert edges == (LEFT, LEFT + 410 - 1), (
        f"the idea box's borders are at {edges}, not at the column's edge {LEFT} and 410px along at "
        f"{LEFT + 409}")
    print(f"\n1440 new project: language x={lang['x']} w={lang['w']}, idea box borders {edges} "
          f"(410 wide from the column's edge {LEFT}); frame {shot}")


def test_the_edit_scenes_view_is_in_the_column_too(app_factory):
    """The fifth view. Its scene fields are sized for about 720px, so inside the 760 column they fit; the
    thing to hold is that the column starts where every other view's does."""
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": W, "height": H})
    a.page.wait_for_timeout(1800)
    a.click_label("Words project")
    a.page.wait_for_timeout(1500)
    a.click_label("Edit scenes")
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the edit view was read"
    shot = a.shot("/downloads/wide_edit_1440.png")
    # the column box, found by what it contains rather than by which child happens to come first: the
    # scene screen's three dropdowns gained accessible names, which put "Palette Indigo" in front of the
    # label this used to start with. The box is the one holding the action row and as wide as the column.
    # the smallest box that holds the action row and is wider than the fields: the root node holds it too,
    # at the full viewport width, and picking by "first match" picked the root.
    boxes = [n for n in nodes if "Re-render" in (n["label"] or "") and 400 < n["w"] < W]
    scene = min(boxes, key=lambda n: n["w"] * n["h"]) if boxes else None
    assert scene, f"the edit view is not on screen; labels were {[n['label'] for n in nodes if n['label']][:20]}"
    assert (scene["x"], scene["w"]) == (LEFT, COL), (
        f"the edit view's column is at x={scene['x']} w={scene['w']}, not {LEFT}/{COL}")
    print(f"\n1440 edit scenes: column x={scene['x']} w={scene['w']}; frame {shot}")
