"""The fallback notice, on the real screen, at a phone width and a desktop width.

When a model refuses, the app swaps it while the user is watching. The screen has to say which model,
why, and what is being tried - in his language - and the two model ids have to read left to right as
latin even though the line above them is Arabic. Flet paints to a canvas, so this reads the semantics
nodes the browser really has and keeps the frame as a picture.

The Gemini endpoint is a stub on 127.0.0.1 that answers 503 for the first model and a script for the
second, so this exercises the real backend, the real fallback and the real screen without a key.
"""
from gexocreator.core.i18n import t
from tests.test_live_client import GOOD, Stub, _make_server

BUSY = {"error": {"code": 503, "status": "UNAVAILABLE",
                  "message": "This model is currently experiencing high demand. Spikes in demand are "
                             "usually temporary. Please try again later."}}
ARABIC = "\u0600-\u06ff"


def _idea_box(a):
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    return box


def _start_a_run_that_falls_back(app_factory, size, lang="ar"):
    stub = Stub()
    stub.scripts = [(503, BUSY), GOOD]
    srv = _make_server(stub)
    port = srv.server_address[1]
    a = app_factory(lang=lang, size=size, env_extra={
        "GEXO_GEMINI_KEY": "stub-key",
        "GEXO_GEMINI_BASE": f"http://127.0.0.1:{port}/v1beta/models/",
        "GEXO_GEMINI_MODELS_URL": f"http://127.0.0.1:{port}/v1beta/models",
    })
    a.click_label(t(lang, "new_project"), exact=True)
    a.scroll_to_bottom()
    box = _idea_box(a)
    a.type_into(box["x"] + box["w"] // 2, box["y"] + box["h"] // 2, "3 tips for saving money")
    a.click_label(t(lang, "generate"), exact=True)
    assert a.wait_for_text("gemini-3.8-flash", timeout=25), (
        "the swap was never said on screen; the screen reads: " + a.texts()[:500])
    return a, stub


def _nodes_with(a, needle):
    """The leaf nodes that carry the text. Flet's semantics tree has ancestors whose label is every
    child's text glued together, so the first match is the whole form; the leaf is the line itself."""
    hits = [n for n in a.nodes() if needle in (n["label"] or "") and n.get("leaf")]
    return sorted(hits, key=lambda n: n["w"] * n["h"])


def test_the_swap_is_said_on_screen_with_the_two_ids_readable(app_factory):
    a, stub = _start_a_run_that_falls_back(app_factory, {"width": 360, "height": 900})
    nodes = _nodes_with(a, "gemini-3.8-flash")
    assert nodes, "the ids are not on screen at 360: " + a.texts()[:400]
    node = nodes[0]
    assert node["w"] > 0 and node["h"] > 0, node
    assert 0 <= node["x"] and node["x"] + node["w"] <= 360, f"the ids run off the screen at 360: {node}"
    ids = node["label"]
    assert "gemini-3.6-flash" in ids, f"the ids line does not say what is being tried: {ids!r}"
    # the bidi property, on the rendered node rather than on the string we built: no Arabic letter
    # may share the line with the ids, because that is what reorders them
    assert not any("\u0600" <= ch <= "\u06ff" for ch in ids), f"Arabic and the ids share one node: {ids!r}"
    assert stub.calls, "the app never called the stub"
    a.shot("/downloads/fallback_notice_360.png")


def test_the_swap_is_said_on_screen_at_desktop_width_too(app_factory):
    a, stub = _start_a_run_that_falls_back(app_factory, {"width": 1440, "height": 900})
    nodes = _nodes_with(a, "gemini-3.8-flash")
    assert nodes, "the ids are not on screen at 1440: " + a.texts()[:400]
    node = nodes[0]
    assert 0 <= node["x"] and node["x"] + node["w"] <= 1440, f"the ids run off the screen at 1440: {node}"
    a.shot("/downloads/fallback_notice_1440.png")
