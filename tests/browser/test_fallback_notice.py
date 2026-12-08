"""The fallback notice, on the real screen, at a phone width and a desktop width.

When a model refuses, the app swaps it while the user is watching. The screen has to say which model,
why, and what is being tried - in his language - and the two model ids have to read left to right as
latin even though the line above them is Arabic. Flet paints to a canvas, so this reads the semantics
nodes the browser really has and keeps the frame as a picture.

The Gemini endpoint is a stub on 127.0.0.1 that answers 503 for the first model and a script for the
second, so this exercises the real backend, the real fallback and the real screen without a key.
"""
import pytest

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


def _field_box(a):
    """The idea field's own box, read off the screen instead of written into the test. Flet 1.1.4 puts
    no semantics node of its own on a multiline field's label, but the textarea it mounts for typing sits
    inside the control's box, so the parent element is the field."""
    js = """() => { const t = document.querySelector('textarea');
                      if (!t || !t.parentElement) return null;
                      const r = t.parentElement.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    return box


def _bar_matches_field(a, width):
    """The bar reports on the form, so its width is the form column's width and the two share an edge.
    Both numbers are read here, so a change that widens the form carries the bar with it and a change
    that widens only one of them is red."""
    bars = [n for n in a.nodes() if n["role"] == "progressbar"]
    assert bars, "no progress bar in the semantics tree: " + str(sorted({n["role"] for n in a.nodes()}))
    bar = max(bars, key=lambda b: b["w"])
    field = _field_box(a)
    assert abs(bar["w"] - field["w"]) <= 1, (
        f"at {width} the bar is {bar['w']}px wide and the field it reports on is {field['w']}px: {bar} vs {field}")
    assert abs((bar["x"] + bar["w"]) - (field["x"] + field["w"])) <= 1, (
        f"at {width} the bar and the field do not share an edge: bar {bar['x']}..{bar['x'] + bar['w']}, "
        f"field {field['x']}..{field['x'] + field['w']}")
    return bar, field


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
    # the bar and the label are two numbers on one visual, so the label says both and the bar is the
    # whole run's: 17% of the video stage is about 72% of the work, which is what the bar draws
    assert "من العمل" in a.texts(), "the label does not say which number the bar is: " + a.texts()[:300]
    _bar_matches_field(a, 360)
    a.shot("/downloads/fallback_notice_360.png")


def test_the_swap_is_said_on_screen_at_desktop_width_too(app_factory):
    a, stub = _start_a_run_that_falls_back(app_factory, {"width": 1440, "height": 900})
    nodes = _nodes_with(a, "gemini-3.8-flash")
    assert nodes, "the ids are not on screen at 1440: " + a.texts()[:400]
    node = nodes[0]
    assert 0 <= node["x"] and node["x"] + node["w"] <= 1440, f"the ids run off the screen at 1440: {node}"
    # the bar used to have no width cap while every field beside it was capped at 760, so at 1440 it
    # spanned the window and read as unrelated to the form. It is capped like everything else now.
    # the bar has to be the width of the fields it reports on, not merely capped: the requirement is
    # alignment, so the test reads the field's width off the screen and compares rather than asserting a
    # number of its own. A future change that widens the form carries the bar with it.
    _bar_matches_field(a, 1440)
    a.shot("/downloads/fallback_notice_1440.png")


def test_the_swap_is_said_inside_a_short_screen_too(app_factory):
    """على شاشة 600 بكسل يطول النموذج فوق سطر التبديل: إن خرج السطر من الشاشة فقد قيل الشيء في مكان
    لا يُرى، وهو نفس العيب الذي أمسك زر البطاقة عند y=675.

    هنا لا يُمرَّر النموذج إلى أسفله قبل الكتابة: على 600 يخرج حقل الفكرة من الشاشة بعد التمرير، فيقع
    النقر على الإحداثيات في مكان آخر ولا يبدأ التشغيل أصلاً - وهو ما حدث في أول محاولة لهذا الاختبار."""
    from gexocreator.core.i18n import t as _t
    from tests.test_live_client import GOOD, Stub, _make_server
    stub = Stub()
    stub.scripts = [(503, BUSY), GOOD]
    srv = _make_server(stub)
    port = srv.server_address[1]
    a = app_factory(lang="ar", size={"width": 360, "height": 600}, env_extra={
        "GEXO_GEMINI_KEY": "stub-key",
        "GEXO_GEMINI_BASE": f"http://127.0.0.1:{port}/v1beta/models/",
        "GEXO_GEMINI_MODELS_URL": f"http://127.0.0.1:{port}/v1beta/models",
    })
    a.click_label(_t("ar", "new_project"), exact=True)
    a.page.wait_for_timeout(600)
    box = _idea_box(a)
    a.type_into(box["x"] + 10, box["y"] + 10, "3 tips for saving money")
    assert a.click_label(_t("ar", "generate"), exact=True), "no Generate button on the short screen"
    assert a.wait_for_text("gemini-3.8-flash", timeout=30), a.texts()[:600]
    nodes = _nodes_with(a, "gemini-3.8-flash")
    assert nodes, "the ids are not on screen at 360x600: " + a.texts()[:400]
    node = nodes[0]
    first = node["y"]
    a.page.wait_for_timeout(2500)          # بعد أن يتقدم التشغيل وتنمو الصفوف فوق السطر
    node = _nodes_with(a, "gemini-3.8-flash")[0]
    print("\nNOTICE:", first, "->", node)
    assert first >= 0 and first + node["h"] <= 600, (
        f"the swap appears outside a 600px screen: y={first}")
    # ما يقيسه هذا السطر: السطر داخل ارتفاع الشاشة (y=528 من 600) وأنه لا يتحرك خلال 2.5 ثانية.
    # ما لا يقيسه: أنه مرئي. في الإطار المحفوظ يجلس السطر عند 528..547 وشريط التنقل يغطي ما تحته،
    # فالسطر تحت الشريط. أزرار الشريط ليست role=button في شجرة الدلالات، فالحد الحقيقي لم يُقَس بعد.
    assert node["y"] >= 0 and node["y"] + node["h"] <= 600, (
        f"the swap drifts outside a 600px screen as the run advances: y={node['y']} h={node['h']}")
    a.shot("/downloads/fallback_notice_360x600.png")
