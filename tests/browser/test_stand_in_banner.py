"""A project rendered by the stand-in backend says so, in a sentence long enough to break a phone layout.

"stand_in_help" is the longest string the app can show - 146 characters in Arabic, 157 in English - and it
sits in a banner across the top of the Publish view. No test had ever rendered it, which is exactly the kind
of state that ends up clipped, wrapped into a paragraph, or pushed past the edge of a 360px screen.
"""
import pytest

from .harness import seed_project

AR = ('تصيير تجريبي: لم يُستخدم مفتاح Gemini، فالنص والصوت بديلان وليسا ناتجًا '
       'حقيقيًا. أوقف الوضع التجريبي وأنشئ الفيديو مرة أخرى للحصول على ناتج حقيقي.')
EN = ('Stand-in render: no Gemini key was used, so the script and the voice are '
       'placeholders, not real output. Turn Demo mode off and generate again for a '
       'real one.')


@pytest.mark.parametrize("w,h,lang", [(360, 800, "ar"), (1440, 900, "en")])
def test_the_stand_in_banner_fits_where_it_sits(app_factory, w, h, lang):
    a = app_factory(seed=lambda home: seed_project(home, title="A stand-in render", with_video=True,
                                                   backend="stand-in"),
                    lang=lang, size={"width": w, "height": h})
    a.page.wait_for_timeout(1500)
    a.click_label("A stand-in render")          # open the project, or Publish has nothing to show
    a.page.wait_for_timeout(1200)
    a.click_label("النشر" if lang == "ar" else "Publish")
    a.page.wait_for_timeout(1500)
    shot = a.shot(f"/downloads/stand_in_banner_{lang}{w}.png",
                  proves=f"the stand-in banner at {w} in {lang}")
    texts = a.texts()
    opening = {"ar": "تصيير تجريبي", "en": "Stand-in render"}[lang]
    full = AR if lang == "ar" else EN
    assert opening in texts, (
        f"a stand-in project does not say it is one: {texts[:400]}; frame {shot}")
    assert full in texts, (
        f"the stand-in banner does not show the whole sentence, so a phone reads a fragment of it: "
        f"{texts[:600]}; frame {shot}")
    ns = a.nodes()
    found = sorted((n for n in ns if opening in n["label"] and n["w"] > 0 and n["h"] > 0),
                   key=lambda n: n["w"] * n["h"])
    assert found, (f"no box carries the stand-in sentence; nodes were "
                   f"{[(n['label'][:30], n['w'], n['h']) for n in ns if n['label']][:16]}; frame {shot}")
    box = found[0]
    assert box["x"] >= 0 and box["x"] + box["w"] <= w, (
        f"the stand-in banner runs past the {w}px viewport: {box}; frame {shot}")
    if w == 1440:
        assert box["x"] >= 340 and box["x"] + box["w"] <= 1100, (
            f"the stand-in banner is outside the 760 reading column at 1440: {box}; frame {shot}")
    assert box["h"] >= 30, (
        f"the stand-in sentence is one 13px line at {w}px, so it cannot have wrapped and must be clipped: "
        f"{box}; frame {shot}")
