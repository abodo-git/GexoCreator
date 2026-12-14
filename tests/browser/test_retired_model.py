"""A model that left the chain, on the real screen.

A project keeps the model it recorded with. When that name is gone the card has to say which model, why,
and the one honest way out - switch the whole project to the model that still exists. Split out of
test_switch_offer.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import json
import os

import pytest

from .harness import seed_project
from .quota_stubs import OTHER, gone_stub, text_gone_stub  # noqa: F401


def test_a_project_recorded_with_a_retired_voice_still_opens_and_gets_the_offer(app_factory, gone_stub):
    """The preview left the chain, not the app. A project that recorded its voice with it must open, keep
    the model it recorded, and reach the same card as any retired voice: the name, the reason, and the one
    honest way out - switch the whole project to the model that still exists."""
    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        return seed_project(home, title="Old voice project", stage="script",
                            voice_model="gemini-2.5-flash-preview-tts")

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("Old voice project")
    assert a.wait_for_text("Old voice project"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("stopped before its video", timeout=40), a.texts()[:600]
    a.click_label("Continue")
    assert a.wait_for_text("no longer", timeout=40), a.texts()[:800]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:1200])
    assert "no longer available" in texts.lower(), texts
    # one id, one place: the sentence stopped spelling the id after it broke mid-word at 360px, and the
    # offer line below carries the model the switch would move to
    assert "gemini-2.5-flash-preview-tts" not in texts, texts
    assert "Would switch to" in texts, texts
    assert "gemini-3.8-flash-tts" in texts, texts
    assert "same wall" not in texts, texts          # nothing on this card mentions a wall
    assert "may have one" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Retry" not in buttons, buttons          # measured failing twice, so it comes off
    card = [x for x in buttons if x in ("Retry", "Switch voice model", "Settings")]
    assert card[:1] == ["Switch voice model"], card  # the only action that resolves the state leads
    a.shot("/downloads/retired_voice_project_360.png")


def test_a_retired_text_model_card_names_it_and_points_at_settings(app_factory, text_gone_stub):
    """The case where the app has nothing to offer except a direction: no switch, no Retry, the model
    named, and the way out named as the button is named. Started from the form, because the script is the
    first thing a new project asks for - a seeded project at script stage would 404 on the voice instead."""
    def seed(home):
        # a key, so the run is real work against the stub and not the offline stand-in; no project, so the
        # form is where a new project starts and the script step is the first call made
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")

    a = app_factory(seed=seed, size={"width": 360, "height": 800})
    a.click_label("New project", exact=True)
    a.scroll_to_bottom()
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    a.type_into(box["x"] + 10, box["y"] + 10, "a topic with no writer")
    assert a.click_label("Generate video", exact=True), "there is no Generate video button"
    assert a.wait_for_text("no longer available", timeout=70), a.texts()[:600]

    a.page.wait_for_timeout(1500)
    texts = " ".join(n["label"] for n in a.nodes() if n["label"])
    print("\nSCREEN:", texts[:900])
    assert "gemini-3.8-flash" in texts, texts
    # الموديل المسحوب: لا زر على البطاقة بعد اليوم، وجملتها هي التي تسمّي المخرج. وزر الإعدادات الذي كان
    # عليها فُتح على نفس الشاشة التي يفتحها الشريط، فلا سياق معه: باب ثانٍ إلى نفس الغرفة ليس مخرجاً.
    assert "Pick another text model in Settings" in texts, texts
    buttons = [n["label"] for n in a.nodes(role="button")]
    assert "Retry" not in buttons, buttons
    assert "Switch voice model" not in buttons, buttons
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n for n in a.nodes() if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(n["y"] for n in navs)
    above = [n for n in a.nodes()
             if n["label"].strip() == "Settings" and n["h"] > 0 and n["y"] < nav_top - 1]
    assert not above, f"the card still carries a second door to Settings: {above}"
    a.shot("/downloads/retired_text_model_360.png")


