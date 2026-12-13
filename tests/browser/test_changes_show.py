"""One browser test per interactive screen: change something, and the change has to be on the screen.

The unit tests call handlers and read the model. They cannot tell a painted screen from a dead one: Flet
draws to a canvas, so a control's value can change in Python and the browser never show it. Each test here
performs one real interaction and asserts on the rendered nodes, and the last one arms a plant that makes
the app stop painting the run's progress - the control that proves these tests can fail.
"""
import os
import shutil
import time

from gexocreator.publish.platforms import PLATFORMS
from tests.test_live_client import GOOD, Stub, _make_server

from .harness import ROOT, seed_project
from .test_first_run import _idea_box


def _plant(tmp_path) -> dict:
    """The app's own path, with the plant first: sitecustomize is imported before the app starts."""
    d = tmp_path / "plant"
    d.mkdir()
    shutil.copyfile(os.path.join(os.path.dirname(__file__), "plant_update.py"), d / "sitecustomize.py")
    return {"PYTHONPATH": f"{d}{os.pathsep}{ROOT}", "GEXO_PLANT_UPDATE": "progress"}


def _labels(a):
    return [n["label"] for n in a.nodes() if n["label"]]


# ---------------------------------------------------------------- the idea form
def test_the_idea_form_keeps_what_the_user_changed(app_factory):
    """A switch that moves on screen and is forgotten by the app looks identical in a unit test. So this
    taps it, reads the browser's own state, then makes the app paint the screen again: only a change the
    app recorded survives that."""
    a = app_factory()
    a.click_label("New project", exact=True)
    before = a.switch_state("Demo")
    a.click_switch("Demo")
    after = a.switch_state("Demo")
    assert after and after != before, f"tapping Demo mode changed nothing on screen: {before!r} -> {after!r}"
    a.click_label("Settings", exact=True)
    a.click_label("New project", exact=True)
    again = a.switch_state("Demo")
    assert again == after, (
        f"the switch went back to {again!r} when the screen was painted again: the app never recorded "
        f"the change ({before!r} -> {after!r})")
    a.shot("/downloads/changes_idea_form.png")


# ---------------------------------------------------------------- the run view
def _drive_a_run(app_factory, env_extra=None, seconds=25):
    """Press Generate on a real idea against a stubbed model, and record every progress line the screen
    showed. The stub answers the script call; the voice stage then fails on its JSON, which is fine - the
    run's progress is what this reads, and it is over before that."""
    stub = Stub()
    stub.scripts = [GOOD]
    srv = _make_server(stub)
    port = srv.server_address[1]
    env = {"GEXO_GEMINI_KEY": "stub-key",
           "GEXO_GEMINI_BASE": f"http://127.0.0.1:{port}/v1beta/models/",
           "GEXO_GEMINI_MODELS_URL": f"http://127.0.0.1:{port}/v1beta/models"}
    env.update(env_extra or {})
    a = app_factory(lang="en", env_extra=env)
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    box = _idea_box(a)
    a.type_into(box["x"] + box["w"] // 2, box["y"] + box["h"] // 2, "3 tips for saving money")
    a.click_label("Generate video", exact=True)
    seen = []
    end = time.time() + seconds
    while time.time() < end:
        for label in _labels(a):
            if "%" in label and label not in seen:
                seen.append(label)
        if len(seen) >= 3:
            break
        a.page.wait_for_timeout(400)
    return a, seen


def test_the_run_view_shows_the_progress_move(app_factory, tmp_path):
    plant = _plant(tmp_path) if os.environ.get("GEXO_PLANT_ME") else None
    a, seen = _drive_a_run(app_factory, plant)
    assert seen, "the run showed no progress line at all: " + a.texts()[:400]
    assert len(seen) >= 2, (
        "the progress line never moved on screen, it only ever said " + repr(seen) + ": " + a.texts()[:400])
    a.shot("/downloads/changes_run_view.png")


def test_a_run_that_never_paints_is_red_for_the_test_above(app_factory, tmp_path):
    """The plant, in the suite: the app's progress never reaches the screen. The test above asserts the
    opposite, so if the plant stopped biting this one goes red and the control is broken rather than
    quietly passing."""
    a, seen = _drive_a_run(app_factory, _plant(tmp_path), seconds=15)
    assert len(seen) <= 1, (
        "with the plant armed the screen still showed " + repr(seen) + ", so the plant did not stop the "
        "paint and the test above proves nothing: " + a.texts()[:400])


# ---------------------------------------------------------------- the publish screen
def test_the_publish_screen_says_the_export_happened(app_factory):
    """Export is the fallback every platform row has, and its only answer is a line on the screen. The row
    is a button that does real work; if the app forgot to say so, the user presses it twice."""
    title = "Export project"
    a = app_factory(seed=lambda h: seed_project(h, title=title, with_video=True),
                    size={"width": 1440, "height": 900})
    a.click_label(title)
    a.page.wait_for_timeout(2500)
    # the project screen has to be up before "Exported" being absent means anything: on the list screen that
    # word is absent too, so the assertion below would pass for a click that went nowhere.
    assert a.wait_for_text("Export pack", timeout=8), (
        "the project screen never opened, so 'Exported' being absent proves nothing: " + a.texts()[:300])
    assert "Exported" not in a.texts(), "the screen says Exported before anything was exported: " + a.texts()[:300]
    a.click_label("Export pack", exact=True)
    assert a.wait_for_text("Exported", timeout=25), (
        "pressing Export pack said nothing on screen: " + a.texts()[:400])
    said = [n["label"] for n in a.nodes() if "Exported" in (n["label"] or "")]
    first = PLATFORMS[next(iter(PLATFORMS))].name
    assert any(first in label for label in said), (
        f"the line does not say which platform was exported ({first}): {said}")
    a.shot("/downloads/changes_publish_screen.png")


# ---------------------------------------------------------------- the form's dropdowns
def test_every_dropdown_says_what_it_is_and_what_it_is_set_to(app_factory):
    """Flet 1.1.4 puts no semantics node on a Dropdown and its event is on_select, not on_change, so the
    form's seven were invisible to a screen reader, unpushable for a test, and any value written on them
    went stale the moment somebody picked another option. Each carries its label and the option's own text
    now, kept current by the control's real event."""
    a = app_factory()
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    expected = ["Content language English", "Aspect ratio 16:9", "Voice Kore", "Scenes 5",
                "Tone Informative", "Music Calm", "Music volume Normal"]
    buttons = {n["label"] for n in a.nodes() if n["role"] == "button"}
    missing = [want for want in expected if want not in buttons]
    assert not missing, f"no semantics node for {missing}; the buttons read {sorted(buttons)[:12]}"
    a.click_label("Scenes 5", exact=True)
    option = next((n for n in a.nodes() if n["label"] == "7" and n["role"] == "button"), None)
    assert option, "pressing Scenes opened no options: " + a.texts()[:300]
    a.tap(option["x"] + option["w"] // 2, option["y"] + option["h"] // 2)
    assert a.wait_for_text("Scenes 7", timeout=8), (
        "after picking 7 the node still reads the value the form opened with: " + a.texts()[:400])
    a.shot("/downloads/changes_dropdowns.png")
