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
def test_the_demo_switch_is_labelled_whole_and_off_when_there_is_no_key(app_factory, w, h, lang):
    a = app_factory(lang=lang, size={"width": w, "height": h})   # a fresh home has no Gemini key
    a.click_label("مشروع جديد" if lang == "ar" else "New project", exact=True)
    a.scroll_to_bottom()
    label = AR if lang == "ar" else EN
    shot = a.shot(f"/downloads/demo_switch_{lang}{w}.png",
                  proves=f"the demo switch on the new-project form at {w} in {lang}")
    assert label in a.texts(), (
        f"the form never says the app is in demo mode: {a.texts()[:600]}; frame {shot}")
    state = a.switch_state(label)
    # This assertion read "true" until 2026-12-17, and that was the defect it should have caught: the switch
    # defaulted ON whenever no key was stored, so the first thing a new install did was render a stand-in
    # video that looked real. The owner's order is that the choice is the person's: off unless they turn it
    # on, with the missing key said on the form. A switch that is on by default is not a choice.
    assert state == "false", (
        f"this install has no Gemini key and the demo switch came up {state!r}: a new person is one tap from "
        f"a stand-in video that looks real; frame {shot}")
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


def test_a_missing_key_is_said_on_the_form_before_the_tap(app_factory):
    """The switch being off is only half of it: the person has to be told why, without hunting for it.

    Before 2026-12-17 the only mention of a missing key was the sentence shown after a tap, and the switch was
    already on so that sentence was never reached. The line now sits on the form, above the fold, in the
    language the app is in.
    """
    a = app_factory(lang="en")          # a fresh home has no Gemini key
    a.click_label("New project", exact=True)
    texts = a.texts()
    assert "No Gemini API key yet" in texts, (
        f"the form never says the key is missing, so the person has to guess: {texts[:400]}")
    boxes = [n for n in a.nodes() if "No Gemini API key yet" in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, f"the sentence has no box on the screen: {texts[:400]}"
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["y"] + box["h"] <= 900, (
        f"the sentence about the missing key is below the fold at 430x900, which is where nobody looks: {box}")
