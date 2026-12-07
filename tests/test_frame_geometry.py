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


def _frame(aspect, lang="en", n=3, title="Start Ridiculously Small", bars=1.0, style=0):
    W, H = ASPECTS[aspect]
    sc = Scene(title=title, style=style,
               bullets=["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"][:n])
    r = SceneRenderer(W, H, lang)
    img = r.frame(sc, 4.0, 6.0, 0, bars=bars if hasattr(bars, '__len__') else [bars] * 28)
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
@pytest.mark.parametrize("n", [1, 2, 3])
def test_the_block_is_centred_in_the_band_above_the_caption_in_the_pixels(aspect, n):
    W, H = ASPECTS[aspect]
    a, L, accent = _frame(aspect, "en", n)
    ink_top, ink_bottom, bars_top, bars_bottom = _measure(a, accent, W, H)
    top, bot = L["band"]
    above, below, tol = ink_top - top, bot - bars_bottom, H * CENTRE_TOL
    assert abs(above - below) <= tol, (f"{aspect} {n} bullets: {above:.0f}px of air above the title and {below:.0f}px "
                                       f"below the bars inside the band {top:.0f}..{bot:.0f}; expected them to match "
                                       f"within {tol:.0f}px")


@pytest.mark.parametrize("style", range(1, len(PALETTES)))
@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_the_gap_and_centring_hold_on_every_palette(aspect, style):
    """The ink finder looks for the palette's own accent colour, so every palette is exercised, not
    only the default."""
    W, H = ASPECTS[aspect]
    a, L, accent = _frame(aspect, "en", 3, style=style)
    ink_top, ink_bottom, bars_top, bars_bottom = _measure(a, accent, W, H)
    gap, tol = bars_top - ink_bottom, H * GAP_TOL
    assert abs(gap - H * 0.05) <= tol, (f"palette {style} {aspect}: bars start {gap}px under the last bullet's ink; "
                                        f"expected {H * 0.05:.0f}px +/- {tol:.0f}")
    top, bot = L["band"]
    above, below = ink_top - top, bot - bars_bottom
    assert abs(above - below) <= H * CENTRE_TOL, (f"palette {style} {aspect}: {above:.0f}px above the title, "
                                                  f"{below:.0f}px below the bars; expected a match within {H * CENTRE_TOL:.0f}px")


def _speech_like(seconds=3.0):
    """A voice-shaped signal: a wandering fundamental with harmonics, syllable-rate loudness, some breath noise.
    A pure tone (the stand-in backend's audio) has one loud band and a floor, which is not a waveform."""
    from gexocreator.video import sfx
    t = np.arange(int(seconds * sfx.SR)) / sfx.SR
    f0 = 120 + 20 * np.sin(2 * np.pi * 0.7 * t)
    ph = 2 * np.pi * np.cumsum(f0) / sfx.SR
    sig = sum((1 / h ** 1.1) * np.sin(h * ph) for h in range(1, 40))
    am = 0.5 + 0.5 * np.sin(2 * np.pi * 4 * t) ** 2
    rng = np.random.default_rng(1)
    return (sig / np.abs(sig).max() * am * 0.5 + 0.02 * rng.standard_normal(len(t))).astype(np.float32)


def test_the_bars_have_a_profile_for_voice_like_audio():
    """Not a fence with one spike: for voice-like audio the 28 bars take many different heights."""
    from gexocreator.video.render import spectrum_bars
    for t in (0.75, 1.75, 2.75):
        b = spectrum_bars(_speech_like(), t)
        distinct = len({round(float(x), 1) for x in b})
        spread = float(b.max() - np.sort(b)[len(b) // 2])
        assert distinct >= 6 and spread >= 0.3, (f"at {t}s the bars take {distinct} distinct heights (want >= 6) "
                                                  f"and the loudest is {spread:.2f} above the median bar (want >= 0.3)")


def _dot_offset(lang, aspect, text):
    """Distance, in ems, between the bullet dot's centre and the first line's ink centre."""
    W, H = ASPECTS[aspect]
    r = SceneRenderer(W, H, lang)
    sc = Scene(title="عنوان" if lang == "ar" else "Title", bullets=[text])
    img = np.asarray(r.frame(sc, 4.0, 10.0, 0, bars=[0.5] * 28)).astype(int)
    bf, lines, bw, yy, dot = r.layout(sc)["bullets"][0]
    x0 = r._bullet_x0(r.layout(sc)["row_w"])
    tx = x0 - dot * 3 - lines[0][1] if r.rtl else x0 + dot * 3
    y0, y1 = max(0, int(yy) - 20), min(H, int(yy) + int(bf.size * 1.4))
    band = img[y0:y1]
    gold = (band[:, :, 0] > 150) & (band[:, :, 1] > 110) & (band[:, :, 2] < 110)
    ys, _ = np.where(gold)
    sub = band[:, max(0, int(tx)):min(W, int(tx + lines[0][1]))]
    white = (sub[:, :, 0] > 200) & (sub[:, :, 1] > 200) & (sub[:, :, 2] > 200)
    wys, _ = np.where(white)
    return ((ys.min() + ys.max()) / 2 - (wys.min() + wys.max()) / 2) / bf.size


@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_the_bullet_dot_is_centred_on_the_first_line_in_both_languages(aspect):
    """Arabic ink sits far lower in its em box than Latin, so a fixed offset from the box top floated the
    dot above the Arabic line by 0.6 em - a pixel-level fault no geometric assertion was checking."""
    for lang, text in (("ar", "قاعدة (Notion [Pro] advanced app) يوميًا هنا الآن"),
                       ("en", "A rule about Notion [Pro] and how to use it daily")):
        off = _dot_offset(lang, aspect, text)
        assert abs(off) <= 0.2, f"{lang} {aspect}: the dot sits {off:+.2f} em from the middle of its line"


STRESS = {
    "en": ("The habit of the morning and the evening in a way that is of the body and of the mind "
           "in the same time of the day with the same care and the same attention to the rest of it."),
    "ar": ("عادات من في على عن مع و أو ثم لكن بل قد هذا هذه ذلك تلك التي الذي كان كانت هو هي ما لا أن إن."),
}


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang", ["en", "ar"])
def test_the_longest_caption_the_chunker_can_make_clears_the_bars(aspect, lang):
    """How much room the caption pill needs is a fact about the chunker, not a constant.

    The pill grows upward as a chunk wraps, so a chunker change that makes longer chunks can push it into
    the audio bars with nothing failing. This renders the longest chunk the chunker can produce - from a
    sentence built to end on function words, which is what the chunker is allowed to extend - and measures
    the air between the bars' lowest pixel and the pill's top edge on the frame itself.
    """
    from gexocreator.video.render import word_timing

    W, H = ASPECTS[aspect]
    sc = Scene(title="Caption check", style=0,
               bullets=["Pick ONE simple habit", "Keep it under 2 minutes", "Avoid habit burnout"])
    r = SceneRenderer(W, H, lang)
    timed = word_timing(STRESS[lang], 0.35, 20.0)
    longest = max(r._caption_chunks(timed, 5 if H > W else 7), key=len)
    t = (timed[longest[0]][1] + timed[longest[-1]][2]) / 2
    frame = r.frame(sc, t, 20.0, 0, accent_words=timed, bars=[0.6] * 28, progress=0.0).convert("RGB")
    a = np.asarray(frame).astype(int)

    dark = a.max(axis=2) < 70                      # the pill is the only near-black block low in the frame
    rows = np.where(dark[int(H * 0.55):].sum(axis=1) > W * 0.30)[0]
    assert len(rows), f"{aspect} {lang}: no caption pill found in the lower half"
    box_top = int(rows.min()) + int(H * 0.55)

    accent = (np.abs(a[:box_top - 4] - np.array(PALETTES[0][2])).sum(axis=2) < 90)
    bar_rows = np.where(accent.sum(axis=1) > W * 0.10)[0]
    assert len(bar_rows), f"{aspect} {lang}: no audio bars found above the caption"
    gap = box_top - int(bar_rows.max())
    assert gap >= H * 0.02, (
        f"{aspect} {lang}: the longest chunk ({len(longest)} words) puts the caption's top edge "
        f"{gap}px under the bars' lowest pixel; the reservation assumes shorter chunks than the "
        f"chunker can now make")
