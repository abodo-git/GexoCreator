"""The line under the credential fields, where a user is asked for a platform's tokens.

`link_help` - "Credentials are stored on this device only." - is the sentence that decides whether a user
hands over a token at all, and it sits in a dialog sized to 360px at every screen width. No test had rendered
it, so whether it fits the dialog it lives in was unknown.
"""
import pytest

from .harness import seed_project

WORDS = {
    "ar": {"link": 'ربط الحساب', "help": 'تُحفظ البيانات على هذا الجهاز فقط.', "cancel": 'إلغاء'},
    "en": {"link": 'Link account', "help": 'Credentials are stored on this device only.', "cancel": 'Cancel'},
}


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (360, 800, "en"), (1440, 900, "en")])
def test_the_credential_dialog_says_where_the_tokens_go(app_factory, w, h, lang):
    wd = WORDS[lang]
    a = app_factory(seed=lambda home: seed_project(home, title="A project to publish", with_video=True),
                    lang=lang, size={"width": w, "height": h})
    a.page.wait_for_timeout(1500)
    a.click_label("A project to publish")
    a.click_label('النشر' if lang == "ar" else 'Publish')
    a.click_label(wd["link"])
    a.page.wait_for_timeout(1000)
    shot = a.shot(f"/downloads/link_dialog_{lang}{w}.png",
                  proves=f"the credential dialog with its help line, at {w} in {lang}")
    texts = a.texts()
    assert wd["help"] in texts, (
        f"the dialog asks for a token without saying where it is kept: {texts[:600]}; frame {shot}")
    ns = a.nodes()
    boxes = [n for n in ns if wd["help"] in n["label"] and n["w"] > 0 and n["h"] > 0]
    assert boxes, (f"no box carries the help line; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = min(boxes, key=lambda n: n["w"] * n["h"])
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the help line runs past the {w}px viewport: {box}; frame {shot}")
    assert box["y"] + box["h"] <= h, (
        f"the help line is below the bottom of the {h}px screen: {box}; frame {shot}")
    # the dialog is a card with a title, fields and two buttons; a help line that is wider than the card it
    # sits in is the failure this test exists for, and the card is the box that holds the line's ancestors
    parent = box["parent"]
    assert parent and box["x"] >= parent["x"] - 1 and box["x"] + box["w"] <= parent["x"] + parent["w"] + 1, (
        f"the help line sticks out of the dialog that holds it: line {box}, parent {parent}; frame {shot}")
    a.click_label(wd["cancel"])
    a.page.wait_for_timeout(800)
    assert wd["help"] not in a.texts(), (
        f"the dialog's own Cancel did not close it: {a.texts()[:400]}; frame {shot}")
