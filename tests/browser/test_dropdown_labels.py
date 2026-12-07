"""Every option a dropdown offers is drawn, and picking one changes what the control says.

These thirteen labels sat on the allowlist as "a choice label inside a dropdown: the dropdown is walked, the
label is not asserted". That was accurate and it was the problem: a menu whose options nobody has ever read
off the screen is a choice the user may not be able to make at all. Each dropdown is opened here, its options
are read from the semantics tree as they are drawn, one is picked, and the control's own label has to follow -
so the test fails on a menu that offers nothing, on an option drawn with the wrong words, and on a pick that
is silently ignored.

The English strings are written out because tests/test_i18n_coverage.py reads them from this file; the table
below is checked against gexocreator/core/i18n.py at import, so a shipped string that changes goes red here
instead of quietly passing.
"""
import pytest

from gexocreator.core.i18n import STRINGS
from .harness import seed_project

# key -> the words the user reads. Both the coverage guard and the assertions below use this table.
WORDS = {
    "tone_energetic": "Energetic",
    "tone_friendly": "Friendly",
    "tone_serious": "Serious",
    "music_upbeat": "Upbeat",
    "music_off": "No music",
    "vol_low": "Low",
    "vol_loud": "Loud",
    "trans_fade": "Fade",
    "trans_slide": "Slide",
    "trans_wipe": "Wipe",
    "trans_zoom": "Zoom",
    "image": "Background picture path (optional)",
    "logo": "Logo image path (optional)",
}


def test_the_words_here_are_the_words_the_app_ships():
    shipped = {k: STRINGS["en"][k] for k in WORDS}
    assert WORDS == shipped, f"the app's words moved: {[k for k in WORDS if WORDS[k] != shipped[k]]}"


def _open(a, label: str) -> set:
    """Press the dropdown carrying this label and return every button label now on the screen."""
    node = next((n for n in a.nodes()
                 if n["label"] == label and n["role"] == "button" and n["w"] > 0 and n["h"] > 0), None)
    assert node, (f"no dropdown labelled {label!r}; the buttons read "
                  f"{[n['label'] for n in a.nodes() if n['role'] == 'button'][:20]}")
    a.tap(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)
    a.page.wait_for_timeout(700)
    return {n["label"] for n in a.nodes() if n["role"] == "button"}


def _field_names(a) -> list:
    """The accessible name of every field on the screen.

    A Flet TextField's label never reaches the semantics tree - it goes on the input's aria-label, which is
    what a screen reader actually reads - so the fields are asked directly rather than through nodes().
    """
    return a.page.evaluate("() => Array.from(document.querySelectorAll('input,textarea'))"
                           ".map(e => e.getAttribute('aria-label') || '')")


def _pick(a, label: str):
    node = next((n for n in a.nodes()
                 if n["label"] == label and n["role"] == "button" and n["w"] > 0 and n["h"] > 0), None)
    assert node, f"the option {label!r} was not drawn where it could be pressed: {a.texts()[:300]}"
    a.tap(node["x"] + node["w"] // 2, node["y"] + node["h"] // 2)


def test_every_choice_in_the_form_dropdowns_is_drawn_and_picking_it_shows(app_factory):
    a = app_factory(size={"width": 1440, "height": 900})
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    cases = [
        ("Tone Informative", {WORDS["tone_energetic"], WORDS["tone_friendly"], WORDS["tone_serious"]},
         WORDS["tone_friendly"], "Tone Friendly"),
        ("Music Calm", {WORDS["music_upbeat"], WORDS["music_off"]}, WORDS["music_upbeat"], "Music Upbeat"),
        ("Music volume Normal", {WORDS["vol_low"], WORDS["vol_loud"]}, WORDS["vol_low"], "Music volume Low"),
    ]
    for opened, want, pick, after in cases:
        got = _open(a, opened)
        missing = want - got
        assert not missing, (f"{opened} drew no {sorted(missing)}; the screen offers {sorted(got)[:20]}")
        _pick(a, pick)
        assert a.wait_for_text(after, timeout=8), (
            f"picking {pick!r} left the control saying something else: {a.texts()[:400]}")
    a.shot("/downloads/dropdown_options_form.png",
           proves="the tone, music and volume dropdowns after picking a non-default option")


def test_every_transition_is_drawn_and_the_optional_paths_are_named(app_factory):
    a = app_factory(seed=lambda home: seed_project(home, title="A project to edit"),
                    size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(1500)
    a.click_label("A project to edit")
    a.click_label("Publish")
    a.click_label("Edit scenes")
    got = _open(a, "Transition Fade")
    want = {WORDS["trans_fade"], WORDS["trans_slide"], WORDS["trans_wipe"], WORDS["trans_zoom"]}
    missing = want - got
    assert not missing, f"the transition menu drew no {sorted(missing)}; it offers {sorted(got)[:20]}"
    _pick(a, WORDS["trans_wipe"])
    assert a.wait_for_text("Transition Wipe", timeout=8), (
        f"picking Wipe left the scene saying something else: {a.texts()[:400]}")
    assert WORDS["image"] in _field_names(a), (
        f"the background picture field has no accessible name on the scene screen: {_field_names(a)}")
    shot = a.shot("/downloads/dropdown_options_scene.png",
                  proves="the scene's transition menu picked to Wipe, and the optional picture field named")


def test_the_logo_field_says_it_is_optional(app_factory):
    a = app_factory(size={"width": 1440, "height": 900})
    a.click_label("Settings")
    a.page.wait_for_timeout(1200)
    ok = a.wait_until(lambda: WORDS["logo"] in _field_names(a), timeout=8)
    assert ok, f"the settings screen's logo field carries no accessible name: {_field_names(a)}"
    shot = a.shot("/downloads/logo_field_named.png", proves="the settings screen's logo field labelled")
    assert shot
