"""The demo switch: an install with no key says out loud that it is not making real output.

The allowlist had this one down as "the banner for an install with no API key". It is not a banner, it is a
switch on the new-project form, and its state is what decides whether the script and the voice are real. A
switch that is on while the app quietly renders stand-ins, or off while it has no key, is the kind of thing a
user only finds out after the video is finished.
"""
import pytest

HOOK_AR = 'ابدأ بجملة جاذبة (هوك)'
HOOK_EN = 'Hook first (open with a one-line hook)'

AR = 'الوضع التجريبي (بدون مفتاح)'
EN = 'Demo mode (no API key)'


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (1440, 900, "en")])
def test_the_demo_switch_is_labelled_whole_and_on_when_there_is_no_key(app_factory, w, h, lang):
    a = app_factory(lang=lang, size={"width": w, "height": h})   # a fresh home has no Gemini key
    a.click_label("مشروع جديد" if lang == "ar" else "New project", exact=True)
    a.scroll_to_bottom()
    label = AR if lang == "ar" else EN
    shot = a.shot(f"/downloads/demo_switch_{lang}{w}.png",
                  proves=f"the demo switch on the new-project form at {w} in {lang}")
    assert label in a.texts(), (
        f"the form never says the app is in demo mode: {a.texts()[:600]}; frame {shot}")
    state = a.switch_state(label)
    assert state == "true", (
        f"this install has no Gemini key, so it can only render stand-ins, but the demo switch reads "
        f"{state!r}: a user is told their video is real when it is not; frame {shot}")
    ns = a.nodes()
    boxes = [n for n in ns if label in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, (f"no box carries the demo label; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the demo switch runs past the {w}px viewport: {box}; frame {shot}")
    assert box["y"] + box["h"] <= h, (
        f"the demo switch is below the bottom of the {h}px screen: {box}; frame {shot}")
    if w == 1440:
        assert box["x"] >= 340 and box["x"] + box["w"] <= 1100, (
            f"the demo switch is outside the 760 reading column at 1440: {box}; frame {shot}")
    assert box["h"] <= 72, (
        f"the demo label is {box['h']}px tall, so it wrapped: it reads as two statements instead of one "
        f"switch; frame {shot}")


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (360, 800, "en"), (1440, 900, "en")])
def test_the_hook_switch_is_labelled_whole_and_on_by_default(app_factory, w, h, lang):
    """The other switch on that form, and the longer label: 38 characters in English.

    It decides whether every video opens on a one-line hook, so a label clipped to "...(open with a one"
    is a setting the user cannot read before changing it. The switch defaults on, and a frame that says
    otherwise is the app contradicting itself.
    """
    a = app_factory(lang=lang, size={"width": w, "height": h})
    a.click_label("مشروع جديد" if lang == "ar" else "New project", exact=True)
    a.scroll_to_bottom()
    label = HOOK_AR if lang == "ar" else HOOK_EN
    shot = a.shot(f"/downloads/hook_switch_{lang}{w}.png",
                  proves=f"the hook switch on the new-project form at {w} in {lang}")
    assert label in a.texts(), (
        f"the hook switch is not labelled with its whole sentence: {a.texts()[:600]}; frame {shot}")
    assert a.switch_state(label) == "true", (
        f"the hook switch is off on a fresh install, so the form disagrees with the app's own default: "
        f"{a.switch_state(label)!r}; frame {shot}")
    ns = a.nodes()
    boxes = [n for n in ns if label in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, (f"no box carries the hook label; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the hook switch runs past the {w}px viewport: {box}; frame {shot}")
    assert box["y"] + box["h"] <= h, (
        f"the hook switch is below the bottom of the {h}px screen: {box}; frame {shot}")
    if w == 1440:
        assert box["x"] >= 340 and box["x"] + box["w"] <= 1100, (
            f"the hook switch is outside the 760 reading column at 1440: {box}; frame {shot}")
    assert box["h"] <= 72, (
        f"the hook label is {box['h']}px tall, so it wrapped: the switch's own sentence is split; "
        f"frame {shot}")
