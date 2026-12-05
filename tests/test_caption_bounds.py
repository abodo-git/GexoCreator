"""A caption chunk must stay inside the frame and inside the space the layout reserved for it.

The layout leaves room above the caption for 3 lines in portrait and 2 in landscape. A chunk of long
words that wraps to more lines would grow the pill upward into the bars. The check decodes the frame:
the pill is the translucent black box, found by its darkening of the background, and it must clear
the bars' last row and fit inside the frame width."""
import numpy as np
import pytest

from gexocreator.core.project import Scene
from gexocreator.video.render import ASPECTS, SceneRenderer

EN_LONG = "internationalization responsibilities extraordinarily uncharacteristically misunderstandings counterproductive characteristics".split()
AR_LONG = "المسؤوليات الاستثنائية التي واجهتها المؤسسات الحكومية والاجتماعية بشكل غير مسبوق".split()


def _timed(words):
    return [(w, 0.3 * i, 0.3 * i + 0.28) for i, w in enumerate(words)]


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,words", [("en", EN_LONG), ("ar", AR_LONG)])
def test_a_chunk_of_long_words_stays_clear_of_the_bars_and_inside_the_frame(aspect, lang, words):
    W, H = ASPECTS[aspect]
    sc = Scene(title="Start Ridiculously Small" if lang == "en" else "تحديد الأولويات",
               bullets=["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"])
    r = SceneRenderer(W, H, lang)
    timed = _timed(words)
    plain = np.asarray(r.frame(sc, 4.0, 10.0, 0, bars=[1.0] * 28)).astype(int)
    for t in (0.1, 1.0, 2.0):                     # several chunks of the same run
        a = np.asarray(r.frame(sc, 4.0, 10.0, 0, accent_words=timed, bars=[1.0] * 28)).astype(int)
        # run the captions at the scene time t (frame time is separate from caption time)
        img = r._captions(__import__("PIL.Image", fromlist=["Image"]).fromarray(plain.astype("uint8")).convert("RGBA"), timed, t, (255, 196, 61))
        a = np.asarray(img.convert("RGB")).astype(int)
        changed = (np.abs(a - plain).sum(axis=2) > 12)
        rows = np.where(changed.any(axis=1))[0]
        cols = np.where(changed.any(axis=0))[0]
        assert rows.size, f"{aspect} {lang} t={t}: no caption was drawn"
        L = r.layout(sc)
        bars_last_row = int(L["bars"][0] + 0.35 * L["bar_h"])
        assert rows.min() >= bars_last_row, (f"{aspect} {lang} t={t}: the caption starts at row {rows.min()} "
                                             f"but the bars end at row {bars_last_row}; they overlap by {bars_last_row - rows.min()}px")
        assert cols.min() >= 0 and cols.max() <= W - 1 and (cols.max() - cols.min()) <= W * 0.98, (
            f"{aspect} {lang} t={t}: the caption spans columns {cols.min()}..{cols.max()} of a {W}px frame")
