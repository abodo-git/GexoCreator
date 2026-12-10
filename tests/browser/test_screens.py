"""What is really on the phone screen: inside the viewport, inside its box, and doing what it says.

Every browser-level defect this app has had was invisible to the unit tests: a 720px field that
pushed the move and delete buttons off a phone, a scene label clipped by a scroll edge, a Continue
button that existed, said Continue, and did nothing because the row swallowed the tap. These tests
measure the rendered page, not the widget tree.

The viewport is 430x900, the narrowest screen the app has to survive. Every screen is measured at
the top: nothing may stick out above the fold, past the sides, or be taller than the screen.

Long screens are scrolled by setting scrollTop on the semantics scroller (a wheel event never reaches the
canvas) and measured again at the bottom.
"""
import pytest

from .harness import TITLE_WITH_TRAILING_COMMA, seed_project

VIEWPORT_W, VIEWPORT_H = 430, 900
CONTROL_ROLES = {"button", "tab", "switch", "textbox", "checkbox", "link"}
ICON_BUTTONS = ("Move up", "Move down", "Delete scene")     # tooltips on the scene row's icon buttons


def _box(n):
    return f"{n['label'][:36]!r} at {n['x']},{n['y']} {n['w']}x{n['h']}"


def _walk(a):
    """Every screen a phone can reach, in the order a thumb reaches them."""
    yield "Projects"
    a.click_label("Editor project")
    yield "Publish"
    a.click_label("Edit scenes")
    yield "Editor"
    a.click_label("New project", exact=True)
    yield "New project"
    a.click_label("Settings", exact=True)
    yield "Settings"


def _seed(home):
    seed_project(home, title="Editor project", backend="stand-in")
    seed_project(home, stage="script", title="Stopped project")


def _sideways(problems, screen, nodes):
    for n in nodes:
        if n["role"] in CONTROL_ROLES and (n["w"] <= 0 or n["h"] <= 0):
            problems.append(f"{screen}: {n['role']} {_box(n)} has no hit area")
        if n["w"] <= 0:
            continue
        if n["x"] < -1 or n["x"] + n["w"] > VIEWPORT_W + 1:
            problems.append(f"{screen}: {_box(n)} runs off the {VIEWPORT_W}px width")


def test_every_control_is_inside_the_viewport_with_a_hit_area(app_factory):
    """A control with no hit area, or one hanging off the screen, cannot be tapped by a thumb.
    The failure message names the control and prints the box it got, not a stack."""
    a = app_factory(seed=_seed)
    problems = []
    for screen in _walk(a):
        at_top = a.nodes()
        _sideways(problems, screen, at_top)
        for n in at_top:
            if n["role"] in CONTROL_ROLES and n["y"] < -1:
                problems.append(f"{screen}: {n['role']} {_box(n)} starts above the top of the screen")
            elif n["role"] in CONTROL_ROLES and n["h"] > VIEWPORT_H:
                problems.append(f"{screen}: {n['role']} {_box(n)} is taller than the whole screen")
        if screen != "Publish":      # the publish screen scrolls by design; its list is long
            for n in at_top:
                if n["role"] in CONTROL_ROLES and n["y"] <= VIEWPORT_H < n["y"] + n["h"]:
                    # these four screens fit on a phone, so a control cut by the bottom edge is a
                    # control the thumb cannot reach
                    problems.append(f"{screen}: {n['role']} {_box(n)} is cut by the bottom edge of the screen")
    assert not problems, "\n".join(problems)


def test_the_scene_rows_icon_buttons_are_on_screen_and_tappable(app_factory):
    """The regression this suite exists for: a fixed-width field pushed the icon buttons past the
    right edge, so the tooltip sat there with nothing to tap under it."""
    a = app_factory(seed=_seed)
    a.click_label("Editor project")
    a.click_label("Edit scenes")
    buttons = [n for n in a.nodes() if n["role"] == "button"]
    problems = []
    widest = max((n["w"] for n in a.nodes()), default=0)
    for tip in ICON_BUTTONS:
        spots = [n for n in a.nodes() if n["label"] == tip]
        assert spots, (f"no {tip!r} tooltip on the editor screen: {len(buttons)} button(s) in the tree, "
                       f"the widest thing on the screen is {widest}px in a {VIEWPORT_W}px viewport, "
                       f"and the scene row's field is "
                       f"{[(n['x'], n['w']) for n in a.nodes() if n['label'].startswith('Scene')]}")
        for s in spots:
            near = [b for b in buttons
                    if s["x"] - 6 <= b["x"] + b["w"] / 2 <= s["x"] + s["w"] + 6
                    and s["y"] - 6 <= b["y"] + b["h"] / 2 <= s["y"] + s["h"] + 6]
            if not near:
                problems.append(f"{tip!r} sits at {s['x']},{s['y']} with no button under it")
            elif any(b["w"] < 32 or b["h"] < 32 for b in near):
                problems.append(f"{tip!r} has a button too small to hit: "
                                + ", ".join(f"{b['w']}x{b['h']}" for b in near))
    assert not problems, "\n".join(problems)


def test_no_label_overflows_the_box_it_sits_in(app_factory):
    """Measured from the boxes the browser gave the text, not the size the widget claims: this is
    the check for a banner running off its card, and for a label squeezed into a sliver."""
    a = app_factory(seed=_seed)
    problems = []
    for screen in _walk(a):
        for state in ("top", "bottom"):
            if state == "bottom":
                a.scroll_to_bottom()
            for n in a.nodes():
                if not n["label"] or n["w"] == 0:
                    continue
                if n["x"] < -1 or n["x"] + n["w"] > VIEWPORT_W + 1:
                    problems.append(f"{screen} ({state}): {_box(n)} runs off the {VIEWPORT_W}px width")
                    continue
                if len(n["label"]) >= 40 and "\n" not in n["label"] and n["h"] < 60:
                    # a long sentence has to wrap to this many lines at 5px a character (a floor:
                    # real text is wider); a box shorter than that is a label cut off by its card
                    need = -(-len(n["label"]) * 5 // max(1, n["w"]))
                    if n["h"] < need * 14:
                        problems.append(f"{screen} ({state}): {_box(n)} is cut off: {len(n['label'])} characters "
                                        f"need {need} line(s), at least {need * 14}px, and the box is {n['h']}px tall")
    assert not problems, "\n".join(problems)


def test_tapping_a_project_row_opens_that_project(app_factory):
    """The row's label says it opens the project, so a tap has to open the project."""
    a = app_factory(seed=_seed)
    a.click_label("Editor project")
    assert a.wait_for_text("Edit scenes"), \
        f"the row did not open a project page; the screen says: {a.texts()[:400]}"


def test_the_resume_card_continue_actually_continues(app_factory):
    """A handler-level test cannot see this one: the button existed, said Continue, and did nothing
    because the ListTile row swallowed the tap. The proof is that the pipeline moves on."""
    from gexocreator.core.project import Project
    paths = {}

    def seed(home):
        paths["stopped"] = seed_project(home, stage="script", title="Stopped project")

    a = app_factory(seed=seed)
    a.click_label("Stopped project")
    hint = "stopped before its video"
    assert a.wait_for_text(hint), f"no resume card: {a.texts()[:400]}"
    a.click_label("Continue")
    assert a.wait_for_text_gone(hint), \
        f"Continue left the resume card in place, so the tap did nothing: {a.texts()[:400]}"
    # the project file is named from its title and renamed when the app saves, so read it fresh
    def current_stage():
        import glob, os
        f = glob.glob(os.path.join(a.home, "projects", "*.json"))[0]
        return Project.load(f).stage

    assert a.wait_until(lambda: current_stage() != "script", 30), \
        f"the card went but the project never left the script stage: {a.texts()[:300]}"


def test_the_no_key_card_agrees_with_the_switch_beside_it(app_factory):
    """If the card says turn Demo mode on, the switch must not be on already: a screen that
    contradicts itself reads as the app being broken."""
    a = app_factory()
    a.click_label("New project", exact=True)
    typed = a.type_into(140, 120, "a short idea for the card test")
    assert typed == "a short idea for the card test", f"the idea field took {typed!r}"
    assert a.switch_state() == "true", "demo mode should start on when there is no key"
    a.click_switch()
    assert a.switch_state() == "false"
    a.click_label("Generate video")
    assert a.wait_for_text("No Gemini API key yet"), f"no card: {a.texts()[:400]}"
    assert a.switch_state() == "false", \
        f"the card says turn Demo mode on but the switch reads {a.switch_state()!r}"


def test_publish_scrolls_as_one_screen_and_its_last_control_clears_the_tab_bar(app_factory):
    """Publish used to keep its header fixed (about 540px) and scroll only the platform list, which left
    193px of scroll viewport on a phone. The whole screen has to scroll, and when it reaches the end
    the last control must sit above the tab bar, not under it."""
    a = app_factory(seed=_seed)
    a.click_label("Editor project")
    tab_top = min(n["y"] for n in a.nodes() if n["role"] == "tab")
    regions = a.scrollers()
    assert regions, "the publish screen has no scrolling region"
    visible = max(r[1] for r in regions)
    assert visible >= 500, (f"only {visible}px of the {VIEWPORT_H}px screen scrolls: the header is fixed and "
                            f"takes the rest, so a phone sees a sliver of the platform list")
    a.scroll_to_bottom()
    controls = [n for n in a.nodes() if n["role"] in ("button", "switch", "textbox") and n["h"] > 0]
    last = max(controls, key=lambda n: n["y"] + n["h"])
    assert last["y"] + last["h"] <= tab_top, (f"after scrolling to the end the last control {_box(last)} ends at "
                                              f"{last['y'] + last['h']}, under the tab bar at {tab_top}")


def test_publish_shows_the_cover_image_inside_the_viewport(app_factory):
    """A project with a finished video shows its cover on Publish; a project made before covers existed
    gets one drawn on first view."""
    a = app_factory(seed=lambda home: seed_project(home, title="Cover project", with_video=True))
    a.click_label("Cover project")
    # the cover is the play control now, so it is labelled as one for a screen reader; wait for it to be
    # drawn rather than for a fixed 1200ms, which is what the cover needs on the slowest machine and never
    # says whether it arrived
    covered = a.wait_until(lambda: any("Play the video" in n["label"] for n in a.nodes()), timeout=8)
    imgs = [n for n in a.nodes() if "Play the video" in n["label"]]
    assert covered and imgs, (
        f"no cover image on the publish screen; labels: {[n['label'][:30] for n in a.nodes()][:12]}")
    n = imgs[0]
    assert n["w"] >= 120 and n["h"] >= 60, f"the cover is {n['w']}x{n['h']}: too small to read as a picture"
    assert n["x"] >= 0 and n["x"] + n["w"] <= VIEWPORT_W and n["y"] >= 0, f"the cover sits outside the viewport: {_box(n)}"
    a.shot("/tmp/pub_cover2.png")


def test_the_publish_tab_asks_for_a_project_instead_of_denying_the_user_has_any(app_factory):
    """With projects on disk, an empty Publish tab must not say "No projects yet".

    Measured on the build before this test: at 360 with a seeded project on the projects screen, opening the
    Publish tab said "No projects yet" - a flat contradiction of the list one tab to the left. The two states
    are different and the screen has to say which one it is in: nothing to open, or nothing open yet.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="en", size={"width": 360, "height": 800})
    assert a.wait_for_text("Words project", timeout=8), (
        f"the seed is not on the projects screen: {a.texts()[:300]}")
    a.click_label("Publish")
    shot = a.shot("/downloads/publish_no_project_360.png",
                  proves="the Publish tab with projects on disk and none open asks for one")
    texts = a.texts()
    assert "No projects yet" not in texts, (
        f"the Publish tab says there are no projects while one is listed on the Projects tab: {texts[:400]}; "
        f"frame {shot}")
    assert "Open a project first" in texts, (
        f"the Publish tab says nothing about opening a project: {texts[:400]}; frame {shot}")


def test_a_first_run_still_says_there_are_no_projects(app_factory):
    """The other half: with nothing on disk the old line is the true one."""
    a = app_factory(lang="en", size={"width": 360, "height": 800})
    a.click_label("Publish")
    assert a.wait_for_text("No projects yet", timeout=8), (
        f"an empty install does not say there are no projects: {a.texts()[:400]}")


def test_the_arabic_publish_tab_asks_for_a_project_too(app_factory):
    """The new line was only ever rendered in English; the Arabic half is a different string and a
    different direction, and an Arabic line is exactly where a copy defect hides.

    Same seed, same 360 phone, Arabic UI: the Publish tab must ask for a project in Arabic and must not
    fall back to the empty-library line.
    """
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang="ar", size={"width": 360, "height": 800})
    a.click_label("النشر")
    shot = a.shot("/downloads/publish_no_project_360_ar.png",
                  proves="the Arabic Publish tab, projects on disk and none open, asks for one")
    asked = a.wait_for_text("افتح مشروعا أولا", timeout=8)
    texts = a.texts()
    assert asked, (
        f"the Arabic Publish tab does not ask for a project: {texts[:400]}; frame {shot}")
    assert "لا توجد مشاريع بعد" not in texts, (
        f"the Arabic Publish tab says there are no projects while one is listed on المشاريع: "
        f"{texts[:400]}; frame {shot}")



@pytest.mark.parametrize("w,h,lang", [(360, 800, "en"), (1440, 900, "en"), (360, 800, "ar"), (1440, 900, "ar")])
def test_the_ask_for_a_project_line_is_centred_like_the_projects_empty_state(app_factory, w, h, lang):
    """One empty state per app, not two. The Projects tab centres its line in the page; the Publish tab
    pinned its line under the title, which reads as a subtitle and makes the same app look unfinished in
    one of its two empty states.

    Measured, not assumed: the line's own box is inside the viewport at both widths, inside the reading
    column at 1440 (760 wide, so 340..1100), and centred between the title and the navigation bar.
    """
    line, nav, tab = {"en": ("Open a project first", "Projects", "Publish"),
                      "ar": ("افتح مشروعا أولا", "المشاريع", "النشر")}[lang]
    a = app_factory(seed=lambda home: seed_project(home, title=TITLE_WITH_TRAILING_COMMA, with_video=True),
                    lang=lang, size={"width": w, "height": h})
    assert a.wait_for_text(TITLE_WITH_TRAILING_COMMA, timeout=8), (
        f"the seeded project never appeared on the projects screen in {lang} at {w}: {a.texts()[:300]}")
    a.click_label(tab)
    assert a.wait_for_text(line, timeout=8), (
        f"the ask-for-a-project line is not on the Publish tab in {lang} at {w}: {a.texts()[:300]}")
    shot = a.shot(f"/downloads/publish_no_project_{lang}{w}.png",
                  proves=f"the ask-for-a-project line centred at {w} in {lang}")
    ns = a.nodes()
    # the line itself, not a container that happens to carry its name: smallest box with that label
    mine = sorted((n for n in ns if n["label"] == line and n["w"] > 0 and n["h"] > 0),
                  key=lambda n: n["w"] * n["h"])
    assert mine, f"no {line!r} node at {w} {lang}: {a.texts()[:300]}; frame {shot}"
    box = mine[0]
    assert box["h"] <= 40 and box["w"] <= 700, (
        f"the {line!r} box is a container, not the line: {_box(box)}; frame {shot}")
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"{line!r} runs past the {w}px viewport at {lang}: {_box(box)}; frame {shot}")
    if w == 1440:
        assert box["x"] >= 340 and box["x"] + box["w"] <= 1100, (
            f"{line!r} is outside the 760 reading column at 1440: {_box(box)}; frame {shot}")
    navs = [n["y"] for n in ns if n["label"] == nav and n["w"] > 0]
    titles = [n["y"] + n["h"] for n in ns if n["label"] in ("GexoCreator", "جيكسو كرييتور") and n["w"] > 0]
    assert navs and titles, f"no navigation bar or title to measure against at {w} {lang}: {a.texts()[:300]}"
    assert box["y"] > min(titles) + 100, (
        f"{line!r} is pinned under the title instead of sitting in the page at {w} {lang}: {_box(box)}, "
        f"title bottom {min(titles)}; frame {shot}")
    middle = (min(titles) + min(navs)) / 2
    centre = box["y"] + box["h"] / 2
    assert abs(centre - middle) <= 24, (
        f"{line!r} is not centred between the title and the nav at {w} {lang}: centre {centre:.0f} "
        f"against a middle of {middle:.0f}; {_box(box)}; frame {shot}")
