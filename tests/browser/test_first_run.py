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


# ---- the warning and the button have to share the screen without touching each other
JS_BOXES = """(needle) => {
  const nodes = Array.from(document.querySelectorAll('flt-semantics'));
  const lab = (e) => ((e.getAttribute('aria-label') || e.textContent || '').trim());
  const box = (e) => { const q = e.getBoundingClientRect();
                       return {x: Math.round(q.x), y: Math.round(q.y), w: Math.round(q.width), h: Math.round(q.height)}; };
  const notes = nodes.filter(e => lab(e).startsWith(needle)).map(box);
  const note = notes.sort((a, b) => a.w * a.h - b.w * b.h)[0] || null;
  const btn = nodes.find(e => e.getAttribute('role') === 'button' && lab(e) === 'Generate video');
  const bb = btn ? box(btn) : null;
  let hit = null;
  if (btn) { const q = btn.getBoundingClientRect();
             const el = document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2);
             hit = !!(el && btn.contains(el)); }
  return {note: note, btn: bb, hitIsButton: hit};
}"""


def _boxes(a, needle):
    return a.page.evaluate(JS_BOXES, needle)


def _overlap(p, q):
    return not (p["x"] + p["w"] <= q["x"] or q["x"] + q["w"] <= p["x"]
                or p["y"] + p["h"] <= q["y"] or q["y"] + q["h"] <= p["y"])


def test_at_360_the_field_the_warning_and_the_button_are_all_on_screen(app_factory):
    """A phone is 360 wide. The message about the field, the field, and the button it tells you to
    press have to be readable at the same time, and nothing may be drawn on top of the button."""
    a = app_factory(size={"width": 360, "height": 800})
    a.click_label("New project", exact=True)
    a.click_label("Generate video", exact=True)
    assert a.wait_for_text(IDEA_NEEDED, timeout=6), "no warning on a 360px screen"
    field = _idea_box(a)
    got = _boxes(a, IDEA_NEEDED)
    note, btn = got["note"], got["btn"]
    assert note, "the warning has no box on the screen"
    assert btn, "the Generate button has no box on the screen"
    for name, b in (("idea field", field), ("warning", note), ("Generate button", btn)):
        assert b["y"] >= 0 and b["y"] + b["h"] <= 800, f"{name} is not fully on a 360x800 screen: {b}"
        assert b["x"] >= 0 and b["x"] + b["w"] <= 360, f"{name} runs off the 360px width: {b}"
    assert not _overlap(note, btn), f"the warning {note} is drawn over the button {btn}"
    assert got["hitIsButton"], "something (a snackbar or a bar) is drawn on top of the Generate button"
    # a line that breaks before its last word leaves that word alone on the next line
    assert note["h"] <= 26, f"the warning wraps: its box is {note['h']}px tall, one line is about 18"
    a.shot("/downloads/first_run_360_together.png")
