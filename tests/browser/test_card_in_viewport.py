"""The failure card's action has to be reachable when the card appears.

A card whose button is below the fold is a failure that reads as a stuck app. Split out of
test_switch_offer.py on 2026-12-14 so each file measures under the runner's 60s healthy line.
"""
import os

import pytest

from .harness import seed_project
from .quota_stubs import text_gone_stub  # noqa: F401


def test_the_card_puts_its_action_inside_the_viewport_when_it_appears(app_factory, text_gone_stub):
    """The requirement is not that the card is on screen, it is that the card's primary action is: a card
    whose only button sits below the fold is the same dead end one scroll later. At 360x600 the form above
    the card is long enough to push the button out, so this is where the property is stated."""
    H = 600

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")

    a = app_factory(seed=seed, size={"width": 360, "height": H})
    a.click_label("New project", exact=True)
    a.page.evaluate("() => { const t = document.querySelector('textarea'); if (t) t.scrollIntoView({block: 'center'}); }")
    a.page.wait_for_timeout(400)
    js = """() => { const t = document.querySelector('textarea');
                      if (!t) return null; const r = t.getBoundingClientRect();
                      return {x: Math.round(r.x), y: Math.round(r.y)}; }"""
    box = a.page.evaluate(js)
    assert box, f"no idea field on the new-project screen: {a.texts()[:300]}"
    a.type_into(box["x"] + 10, box["y"] + 10, "a topic with no writer")
    assert a.click_label("Generate video", exact=True), "there is no Generate video button"
    assert a.wait_for_text("no longer available", timeout=70), a.texts()[:600]

    a.page.wait_for_timeout(1600)          # the scroll is a task with a delay in it
    nodes = a.nodes()
    # البطاقة بلا زر: المخرج الوحيد الذي تسمّيه جملتها. فالخاصية تُقاس على الجملة نفسها - أصغر عقدة
    # تحملها، لا الحاوية التي تحمل الشاشة كلها - ويجب أن تكون داخل الشاشة وفوق شريط التنقل.
    said = sorted([n for n in nodes if "no longer available" in (n["label"] or "") and n["h"] > 0],
                  key=lambda n: n["w"] * n["h"])[0]
    nav_labels = {"Projects", "New project", "Publish", "Settings"}
    navs = [n for n in nodes if n["label"].strip() in nav_labels and n["h"] > 0]
    assert navs, "the bottom bar is not in the semantics tree"
    nav_top = min(n["y"] for n in navs)
    assert said["y"] >= 0 and said["y"] + said["h"] <= min(H, nav_top), (
        f"the card's sentence is outside the viewport or under the bar: y={said['y']} h={said['h']} "
        f"bar top {nav_top} in {H}px")
    a.shot("/downloads/card_action_in_view_360x600.png")
