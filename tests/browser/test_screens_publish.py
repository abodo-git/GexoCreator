"""What the publish and projects screens say, and where their controls land.

Split out of test_screens.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import pytest

from .screen_helpers import (CONTROL_ROLES, ICON_BUTTONS, TITLE_WITH_TRAILING_COMMA,  # noqa: F401
                             VIEWPORT_H, VIEWPORT_W,
                             _box, _seed, _sideways, _walk, seed_project)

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
