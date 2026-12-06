"""The content column at a desktop width.

760 is the reading measure - roughly the line length a caption should be read at - and it does not grow to
fill a window. What this guards is where that column sits and what it lines up with, which is the thing that
looked unfinished at 1440: the body was only as wide as its content, so the column sat at x=24 with 656px of
nothing beside it, and the platform rows were inset from the caption box above them by the ListTile's own
content padding - a name starting 15px right of the caption's edge and buttons stopping 24px short of its
right edge.
"""
from .harness import seed_project
from .test_publish_edges import _settled_frame_and_nodes

W, H = 1440, 900
COL = 760
LEFT = (W - COL) // 2          # where a centred 760 column starts in a 1440 window


def test_the_column_is_centred_at_1440_and_the_rows_span_it_edge_to_edge(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="Words project,", with_video=True),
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
