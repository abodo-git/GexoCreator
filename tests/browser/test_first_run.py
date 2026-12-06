"""The first minute of somebody who has never seen the app.

Every other browser test starts from a project seeded on disk. This one starts from an empty folder,
which is what a new user actually gets, and presses the only button that moves forward. On an empty
form that button used to do nothing at all: no message, no focus, no project, the same screen forever.
A person cannot tell a dead button from a slow one, so the app has to say what it is waiting for.
"""
import os

IDEA_NEEDED = "Type your idea first"


def _projects(home):
    d = os.path.join(home, "projects")
    return [f for f in os.listdir(d) if f.endswith(".json")] if os.path.isdir(d) else []


def _idea_box(a):
    """The idea field's editing element. Flet 1.1.4 exposes no semantics node for a multiline field,
    so the box is read from the textarea the browser really has."""
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    return box


def test_generate_with_an_empty_idea_says_what_it_is_waiting_for(app_factory):
    a = app_factory()
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    assert _idea_box(a)["h"] > 0, "the idea field is not on screen"
    assert a.click_label("Generate video", exact=True), "there is no Generate video button"
    assert a.wait_for_text(IDEA_NEEDED, timeout=6), (
        "pressing Generate video with an empty idea said nothing; the screen still reads: "
        + a.texts()[:400])
    assert not _projects(a.home), f"an empty idea started a project: {_projects(a.home)}"
    a.shot("/downloads/first_run_empty_idea.png")


def test_typing_the_idea_clears_the_warning(app_factory):
    a = app_factory()
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    a.click_label("Generate video", exact=True)
    assert a.wait_for_text(IDEA_NEEDED, timeout=6), "no warning to clear"
    box = _idea_box(a)
    a.type_into(box["x"] + box["w"] // 2, box["y"] + box["h"] // 2, "3 tips for saving money")
    assert a.wait_for_text_gone(IDEA_NEEDED, timeout=6), (
        "the warning stayed after the idea was typed: " + a.texts()[:400])
    a.shot("/downloads/first_run_typed.png")
