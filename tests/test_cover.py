"""The cover still, measured on its pixels: centred, the bar a steady gap under the letters, inside the
margins, one per video, and copied into every export pack."""
import os
import numpy as np
import pytest
from PIL import Image, ImageFilter

from gexocreator.core.project import Project, Scene
from gexocreator.video.cover import render_cover, cover_path
from gexocreator.video.render import ASPECTS, PALETTES

TITLES = {"en": ["Start Small", "How to build a habit that actually lasts through the whole busy year"],
          "ar": ["ابدأ بشيء صغير جدا", "ابدأ بشيء صغير جدًا مع Notion وتطبيق (Google Docs) لمدة 2-minute"]}


def _measure(tmp_path, aspect, lang, title, style=2):
    p = Project(title=title, lang=lang, aspect=aspect, scenes=[Scene(style=style)])
    out = render_cover(p, str(tmp_path / "c.png"))
    a = np.asarray(Image.open(out).convert("RGB")).astype(int)
    H, W = a.shape[:2]
    accent = np.array(PALETTES[style % len(PALETTES)][2])
    white = a.min(axis=2) >= 235
    bar = np.abs(a - accent).sum(axis=2) < 60
    wr = np.where(white.any(axis=1))[0]
    br = np.where(bar.sum(axis=1) > W * 0.2)[0]
    assert len(wr) and len(br), "no title ink or no accent bar on the cover"
    return a, W, H, wr.min(), wr.max(), br.min(), br.max(), np.where(white.any(axis=0))[0]


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang", ["en", "ar"])
@pytest.mark.parametrize("which", [0, 1])
def test_cover_is_centred_with_a_steady_gap_and_inside_margins(tmp_path, aspect, lang, which):
    a, W, H, it, ib, bt, bb, cols = _measure(tmp_path, aspect, lang, TITLES[lang][which])
    block_mid = (it + bb) / 2
    assert abs(block_mid - H / 2) <= H * 0.02, f"{aspect} {lang}: title block centre {block_mid:.0f}, frame centre {H / 2:.0f}"
    gap = bt - ib
    fs = min(W, H) * 0.14
    assert 0.05 * fs <= gap <= 0.4 * fs, f"{aspect} {lang}: gap between letters and bar is {gap}px (font size ~{fs:.0f})"
    assert cols.min() >= W * 0.06 and cols.max() <= W * 0.94, f"{aspect} {lang}: ink spans {cols.min()}..{cols.max()} of {W}"


def test_cover_follows_the_first_scenes_palette(tmp_path):
    seen = set()
    for style in range(len(PALETTES)):
        a, *_ = _measure(tmp_path, "16:9", "en", "Start Small", style)
        seen.add(tuple(a[a.shape[0] // 20, a.shape[1] // 2]))
    assert len(seen) == len(PALETTES), f"covers for {len(PALETTES)} palettes have only {len(seen)} distinct backgrounds"


def test_video_stage_leaves_a_cover_beside_the_video_and_export_copies_it(tmp_path, monkeypatch):
    from gexocreator.core import pipeline
    from gexocreator.publish.export import export_pack
    monkeypatch.setenv("GEXO_X264_PRESET", "ultrafast")
    p = pipeline.run_all(Project(idea="habits", lang="en"), str(tmp_path / "w"), demo=True, n_scenes=2)
    cp = cover_path(p.video_path)
    assert os.path.exists(cp), f"no cover next to {p.video_path}"
    assert Image.open(cp).size == ASPECTS[p.aspect]
    d = export_pack(p, "telegram", str(tmp_path / "out"))
    assert os.path.exists(os.path.join(d, "cover.png")), f"export pack {os.listdir(d)} has no cover.png"


def _luma(a):
    """Relative luminance as WCAG defines it (sRGB decoded to linear light)."""
    c = a / 255
    lin = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


@pytest.mark.parametrize("kind", ["white", "checker", "noise"])
@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_the_title_stays_readable_over_a_bright_or_busy_picture(tmp_path, kind, aspect):
    """The worst backgrounds for white text: a plain white photo, a hard checkerboard, bright noise."""
    W, H = ASPECTS[aspect]
    if kind == "white":
        pic = np.full((H, W, 3), 255, np.uint8)
    elif kind == "checker":
        yy, xx = np.mgrid[0:H, 0:W]
        pic = np.where(((yy // 40 + xx // 40) % 2)[..., None] == 0, 255, 200).astype(np.uint8).repeat(3, axis=2)
    else:
        pic = np.random.default_rng(3).integers(170, 256, (H, W, 3)).astype(np.uint8)
    pp = str(tmp_path / "pic.png")
    Image.fromarray(pic).save(pp)
    p = Project(title="Start Ridiculously Small", lang="en", aspect=aspect, scenes=[Scene(style=0, image_path=pp)])
    out = render_cover(p, str(tmp_path / "c.png"))
    a = np.asarray(Image.open(out).convert("RGB")).astype(float)
    ink = a.min(axis=2) >= 235
    rows = np.where(ink.any(axis=1))[0]
    assert len(rows), "no title ink over the picture"
    top, bot = rows.min(), rows.max()
    box = _luma(a[top:bot + 1])
    bg = np.median(box[~ink[top:bot + 1]])
    ratio = (1.0 + 0.05) / (bg + 0.05)
    assert ratio >= 7.0, f"{kind} {aspect}: title white on background luminance {bg:.3f}, contrast {ratio:.1f}:1 (want 7, the WCAG AAA level, because a cover is read as a small thumbnail)"


FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "sky_silhouette.jpg")


@pytest.mark.parametrize("aspect", list(ASPECTS))
@pytest.mark.parametrize("lang,title", [("en", "Start Ridiculously Small"),
                                        ("ar", "ابدأ بشيء صغير جدًا")])
def test_the_title_holds_contrast_over_a_real_photograph(tmp_path, aspect, lang, title):
    """A real photograph, not a synthetic backdrop: a blown sky above a dark silhouette, both extremes in
    one frame, which is what a phone camera hands you and what a flat panel hides.

    Contrast is measured per glyph. For every ink pixel, the brightest background pixel within five pixels
    of it is the thing that letter is actually read against - not the panel's average, which is how a
    blown highlight behind one word passed three times before. The fixture is checked for its extremes
    first, so it cannot quietly stop being the hard case it was chosen for."""
    pic = Image.open(FIXTURE).convert("RGB")
    pl = _luma(np.asarray(pic).astype(float))
    assert pl.max() > 0.9, "the fixture lost its blown highlight"
    assert (pl < 0.02).mean() > 0.15, "the fixture lost its dark subject"
    p = Project(title=title, lang=lang, aspect=aspect, scenes=[Scene(style=0, image_path=FIXTURE)])
    out = render_cover(p, str(tmp_path / "c.png"))
    a = np.asarray(Image.open(out).convert("RGB")).astype(float)
    # Where the letters are: the same title over a black frame, where only the glyphs can be white. The
    # photograph's own blown sky is white too, so reading the ink off the real cover counts sky as letters.
    W, H = ASPECTS[aspect]
    black = str(tmp_path / "black.png")
    Image.fromarray(np.zeros((H, W, 3), np.uint8)).save(black)
    mask_png = render_cover(Project(title=title, lang=lang, aspect=aspect,
                                   scenes=[Scene(style=0, image_path=black)]), str(tmp_path / "mask.png"))
    cov = np.asarray(Image.open(mask_png).convert("RGB")).min(axis=2)
    glyph = cov >= 24      # any coverage at all: an antialiased edge pixel is part of the letter, and
                           # counting the letter's own soft edge as background read 3.4:1 on a frame that
                           # is really 14:1 - the third time this instrument has cried wolf
    ink = cov >= 235       # the letter's body, where the reading actually happens
    assert ink.sum() > 500, f"no title ink measured ({int(ink.sum())} px)"
    lum = _luma(a)
    bg = np.where(glyph, 0.0, lum)      # a letter's own antialiased edge is not the background behind it
    near = np.asarray(Image.fromarray(bg.astype(np.float32), mode="F").filter(ImageFilter.MaxFilter(11)))
    worst = float(near[ink].max())
    ratio = 1.05 / (worst + 0.05)
    assert ratio >= 7.0, (f"{lang} {aspect}: worst local background beside the title has luminance "
                          f"{worst:.3f}, contrast {ratio:.1f}:1 (want 7)")
    # and the frame still has to be a photograph: the darkening is spent on the ink, not on the picture.
    # A flat panel bought 14:1 and took this photo's mean from 82 to 41 with its sky from 40 to 6.
    bare = np.asarray(Image.open(render_cover(
        Project(title="", lang=lang, aspect=aspect, scenes=[Scene(style=0, image_path=FIXTURE)]),
        str(tmp_path / "bare.png"))).convert("RGB")).astype(float)
    keep_mean = a.mean() / bare.mean()
    keep_high = np.percentile(a, 90) / max(1.0, np.percentile(bare, 90))
    assert keep_mean >= 0.8, (f"{lang} {aspect}: the cover keeps {keep_mean:.0%} of the picture's mean "
                              f"brightness; the darkening has eaten the photograph")
    assert keep_high >= 0.65, (f"{lang} {aspect}: the cover keeps {keep_high:.0%} of the picture's bright "
                               f"pixels; the highlights are gone")


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
@pytest.mark.parametrize("aspect", ["16:9", "9:16"])
def test_a_blank_title_still_renders_a_cover(tmp_path, blank, aspect):
    """A field somebody can blank is a field somebody will blank: render_cover used to raise on
    rows.min() when the title was empty."""
    p = Project(title=blank, lang="en", aspect=aspect, scenes=[Scene(style=0)])
    out = render_cover(p, str(tmp_path / "blank.png"))
    a = np.asarray(Image.open(out).convert("RGB"))
    assert a.shape[:2] == (ASPECTS[aspect][1], ASPECTS[aspect][0])
    assert a.std() > 2, "the frame is a flat colour, not a cover"


def test_the_darkening_profile_has_no_kink():
    """The seam is in the second difference, not the first.

    A rectangle with a falloff hung on it is continuous - every neighbouring pair differs by about the same
    small step - but its slope jumps at the rectangle's edge, and the eye reads that jump as an edge. So this
    measures the second difference of the profile itself, before compositing, where it is not quantised to
    1/255 or buried under the letters' shadows. It also builds the profile it replaced and asserts that the
    measurement can see its kink, so a pass here means something.
    """
    from gexocreator.video.cover import title_darkening
    W = H = 1000
    cx = cy = 500
    hx, hy, fall = 420, 220, 130
    prof = title_darkening(W, H, cx, cy, hx, hy)
    kink = lambda p: float(np.abs(np.diff(np.diff(p))).max())   # noqa: E731
    across, down = kink(prof[H // 2]), kink(prof[:, W // 2])
    assert across <= 0.0015 and down <= 0.0015, (
        f"the darkening has a slope jump: second difference {across:.5f} across, {down:.5f} down")
    xs = np.arange(W)
    inner = hx - fall
    old_profile = np.where(np.abs(xs - cx) <= inner, 1.0,
                           np.clip(1 - (np.abs(xs - cx) - inner) / fall, 0, 1) ** 1.5) * 0.72
    assert kink(old_profile) >= 5 * max(across, 1e-9), (
        "this measurement cannot see the kink it exists to catch - the old profile reads "
        f"{kink(old_profile):.5f} against {across:.5f}, so it would pass anything")


@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_the_darkening_behind_the_title_has_no_visible_edge(tmp_path, aspect):
    """The treatment must not become a shape in the picture.

    The first gradient was flat inside a rectangle and decayed outside it, and the rectangle's own edges
    showed against the photograph as a box of darkening - visible in a frame, invisible to a contrast test.
    A flat mid-grey photo isolates the treatment from the picture: every level change left on the frame is
    the treatment's own. Letters and their shadows are excluded, then no step between neighbouring pixels
    may exceed three levels. The smoothstep shoulder reads 1 level; a rectangular edge reads 9 or more.
    """
    W, H = ASPECTS[aspect]
    flat = str(tmp_path / "flat.png")
    Image.fromarray(np.full((H, W, 3), 128, np.uint8)).save(flat)
    p = Project(title="Start Ridiculously Small", lang="en", aspect=aspect, scenes=[Scene(style=0, image_path=flat)])
    a = np.asarray(Image.open(render_cover(p, str(tmp_path / "c.png"))).convert("RGB")).astype(int)[..., 0]
    ink = a >= 235
    near = np.asarray(Image.fromarray((ink * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(15))) > 0
    h = np.abs(np.diff(a, axis=1))[~near[:, 1:] | ~near[:, :-1]]
    v = np.abs(np.diff(a, axis=0))[~near[1:, :] | ~near[:-1, :]]
    assert h.max() <= 3 and v.max() <= 3, (
        f"{aspect}: the darkening shows an edge - biggest step {int(h.max())} px across, {int(v.max())} down "
        f"(want <= 3, a gradient with no boundary)")
