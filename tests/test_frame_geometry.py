"""The layout rule, measured on a decoded frame instead of read off the layout dict.

The unit tests in test_pipeline.py assert the gap and the centring on the layout model. This test
renders a real frame, finds the ink in the pixels, and measures: the bar band hangs a fixed gap under the
last bullet's ink, and the block (title top to bar bottom) is centred in the band above the caption.
Ink is found by colour: bullet and title text is near white, the bars are the palette's accent colour.
Tolerances are a few pixels because glyph edges are anti-aliased and descenders hang below the baseline."""
import numpy as np
import pytest

from gexocreator.core.project import Scene
from gexocreator.video.render import ASPECTS, PALETTES, SceneRenderer

GAP_TOL = 0.012      # of the frame height
CENTRE_TOL = 0.012


def _frame(aspect, lang="en", n=3, title="Start Ridiculously Small", bars=1.0):
    W, H = ASPECTS[aspect]
    sc = Scene(title=title, bullets=["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"][:n])
    r = SceneRenderer(W, H, lang)
    img = r.frame(sc, 4.0, 6.0, 0, bars=[bars] * 28)
    return np.asarray(img).astype(int), r.layout(sc), PALETTES[sc.style % len(PALETTES)][2]


def _measure(a, accent, W, H):
    white = (a.min(axis=2) >= 235)
    accent_px = (np.abs(a - np.array(accent)).sum(axis=2) < 90)
    cols = slice(int(W * 0.27), int(W * 0.73))          # inside the bar band, clear of the bullet dots
    white_rows = np.where(white[:int(H * 0.86)].any(axis=1))[0]
    ink_top, ink_bottom = int(white_rows.min()), int(white_rows.max())
    bar_rows = np.where(accent_px[ink_bottom + 1:, cols].sum(axis=1) > (W * 0.46) * 0.5)[0] + ink_bottom + 1
    return ink_top, ink_bottom, int(bar_rows.min()), int(bar_rows.max())


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,title", [("en", "Start Ridiculously Small"), ("ar", "تحديد الأولويات في بداية اليوم")])
def test_bars_hang_a_fixed_gap_under_the_last_bullet_in_the_pixels(aspect, lang, title):
    W, H = ASPECTS[aspect]
    a, L, accent = _frame(aspect, lang, 3, title)
    ink_top, ink_bottom, bars_top, bars_bottom = _measure(a, accent, W, H)
    gap, want, tol = bars_top - ink_bottom, H * 0.05, H * GAP_TOL
    assert abs(gap - want) <= tol, (f"{aspect} {lang}: the bars start {gap}px under the last bullet's ink "
                                    f"(ink ends row {ink_bottom}, bars start row {bars_top}); expected {want:.0f}px +/- {tol:.0f}")


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("n", [2, 3])
def test_the_block_is_centred_in_the_band_above_the_caption_in_the_pixels(aspect, n):
    W, H = ASPECTS[aspect]
    a, L, accent = _frame(aspect, "en", n)
    ink_top, ink_bottom, bars_top, bars_bottom = _measure(a, accent, W, H)
    top, bot = L["band"]
    above, below, tol = ink_top - top, bot - bars_bottom, H * CENTRE_TOL
    assert abs(above - below) <= tol, (f"{aspect} {n} bullets: {above:.0f}px of air above the title and {below:.0f}px "
                                       f"below the bars inside the band {top:.0f}..{bot:.0f}; expected them to match "
                                       f"within {tol:.0f}px")
