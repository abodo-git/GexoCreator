"""The reading column in Arabic, at a desktop width.

The English views were measured into the 760 column one at a time, and every one of those fixes was a
layout change, which is exactly the kind of change that leaves the mirrored side behind. In Arabic the
column is the same 760 in the same place, and the invariant is the mirror image of the English one: a form
starts on the column's *right* edge at 1100 and grows leftwards, where in English it starts at 340 and
grows rightwards. So the English test's "starts at 340" would pass a broken Arabic form that ran off the
right of the window, and this file asserts the edge that matters in right-to-left flow.

Two things per view: nothing labelled reaches outside the column, and one anchor sits on the column's right
edge. A view that quietly went back to full width would fail both.
"""
from .harness import TITLE_WITH_TRAILING_COMMA, seed_project
from .test_publish_edges import _settled_frame_and_nodes

W, H = 1440, 900
LEFT, COL = 340, 760
RIGHT = LEFT + COL          # the column's right edge: where an Arabic form starts
NAV_Y = 820                 # the navigation bar's top: its tabs span the window by design


CONTROLS = {"button", "tab", "switch", "textbox", "combobox", "link", "checkbox", "radio", "slider",
            "menuitem", "spinbutton"}


def _controls_outside_column(nodes):
    """Controls that reach past the column on either side.

    Controls, not every node: the page root and the scroll body are the window's width by design, and the
    navigation bar spans it by a decision recorded in the plan. A control is the thing that goes wrong when a
    view is left at full width - a row, a field, a button - and it keeps a role in the accessibility tree, so
    the check reads roles rather than guessing from sizes.
    """
    out = []
    for n in nodes:
        if n.get("role") not in CONTROLS or not n["label"] or n["y"] >= NAV_Y:
            continue
        if n["x"] < LEFT - 1 or n["x"] + n["w"] > RIGHT + 1:
            out.append(f"{n['label'][:30]!r} ({n['role']}) at {n['x']},{n['y']} {n['w']}x{n['h']}")
    return out


def _check(nodes, view, anchor_prefix):
    """The two invariants, with the view named in the failure so a red run says which one."""
    outside = _controls_outside_column(nodes)
    assert not outside, (
        f"in the Arabic {view} these controls reach outside the {COL}px column at {LEFT}..{RIGHT}: {outside}")
    anchor = next((n for n in nodes if n["label"].startswith(anchor_prefix) and n["w"] <= COL), None)
    assert anchor, (f"no node labelled {anchor_prefix!r} in the Arabic {view}; labels were "
                    f"{[n['label'] for n in nodes if n['label']][:20]}")
    assert anchor["x"] + anchor["w"] == RIGHT, (
        f"the Arabic {view}'s {anchor_prefix!r} ends at x={anchor['x'] + anchor['w']}, not on the column's "
        f"right edge at {RIGHT}: {anchor['label'][:30]!r} is {anchor['w']}px wide from {anchor['x']}")
    return anchor


def test_the_arabic_views_all_sit_in_the_reading_column_at_1440(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": W, "height": H})
    a.page.wait_for_timeout(2000)
    seen = []

    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic projects list was read"
    # the row's accessible name starts with its trailing control: the More menu, as in the English test
    row = _check(nodes, "projects list", "المزيد")
    assert (row["x"], row["w"]) == (LEFT, COL), (
        f"the Arabic project row is at x={row['x']} w={row['w']}, not in the {COL}px column")
    seen.append(a.shot("/downloads/ar_projects_1440.png",
                       proves="the Arabic projects row sits in the 340..1100 reading column"))

    a.click_label("مشروع جديد")
    a.page.wait_for_timeout(1800)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic new-project form was read"
    _check(nodes, "new-project form", "لغة المحتوى")
    seen.append(a.shot("/downloads/ar_new_1440.png",
                       proves="the Arabic new-project form ends on the column's right edge at 1100"))

    a.click_label("المشاريع")
    a.page.wait_for_timeout(1800)
    a.click_label("Words project")
    a.page.wait_for_timeout(1800)
    a.scroll_frac(0.0)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic project view was read"
    cap = _check(nodes, "project view", "نص المنشور")
    assert (cap["x"], cap["w"]) == (LEFT, COL), (
        f"the Arabic caption box is at x={cap['x']} w={cap['w']}, not in the {COL}px column")
    seen.append(a.shot("/downloads/ar_project_1440.png",
                       proves="the Arabic project view's caption box spans the 340..1100 column"))

    a.click_label("تعديل المشاهد")
    a.page.wait_for_timeout(1800)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic edit view was read"
    _check(nodes, "edit-scenes view", "إعادة التصيير")
    seen.append(a.shot("/downloads/ar_edit_1440.png",
                       proves="the Arabic edit-scenes controls end on the column's right edge at 1100"))

    a.click_label("الإعدادات")
    a.page.wait_for_timeout(1800)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic settings were read"
    # the settings fields carry no accessible name of their own - a text field's label is its value - so the
    # anchor here is the Save button, which is the rightmost control of the form's button row in Arabic
    _check(nodes, "settings", "حفظ")
    seen.append(a.shot("/downloads/ar_settings_1440.png",
                       proves="the Arabic settings fields end on the column's right edge at 1100"))

    print(f"\nArabic views in the column at {W}: {len(seen)} frames; {', '.join(seen)}")


def test_the_platforms_are_named_in_arabic(app_factory):
    """The publish section's platform names in Arabic, not the registry's English.

    Found by eye in a failure frame on 2026-12-10: an Arabic RTL publish screen with "Telegram channel" in
    Latin above "جزء التصدير". The registry's `Platform.name` was printed raw at every display site, so all
    thirteen platforms read as English on an Arabic screen - and three tests asserted that English string, so
    the defect had owners keeping it green.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": W, "height": H})
    a.page.wait_for_timeout(2000)
    a.click_label("Words project")
    a.page.wait_for_timeout(1800)
    im, nodes, moved = _settled_frame_and_nodes(a)
    assert not moved, "the canvas was still moving when the Arabic publish section was read"
    labels = [n["label"] for n in nodes if n["label"]]
    english = [x for x in labels if "Telegram channel" in x]
    arabic = [x for x in labels if "تيليجرام" in x]
    assert not english, (
        f"the Arabic screen still names the platform in English: {english[:5]}; every label was {labels[:25]}")
    assert arabic, f"no Arabic platform name on the Arabic publish section; labels were {labels[:25]}"
    a.shot("/downloads/ar_platform_names.png",
           proves="the Arabic publish section names its platforms in Arabic")
