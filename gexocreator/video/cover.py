"""Cover image: the still a platform shows before the video plays.

Drawn by the same renderer as the video (same palette, picture, logo, RTL and wrapping rules) from the
first scene's style, so a cover always looks like the video it belongs to. No account or network."""
from __future__ import annotations
import os
import numpy as np
from PIL import Image

from ..core import atomic

# How dark the picture goes behind the title, and how fast that darkening fades away from the words.
# A flat panel at 78% over the whole block took a real photograph's mean from 82 to 41 and its sky from 40
# to 6, buying 14:1 of contrast where 7:1 is the ask: the surplus was paid for out of the picture.
TITLE_PEAK = 0.72        # alpha right behind the ink
TITLE_SHOULDER = 0.35    # share of the reach that is the fade; the rest is the flat core
TITLE_FALL = 0.9         # how far the gradient reaches, in font sizes


def title_darkening(W, H, cx, cy, hx, hy, shoulder=TITLE_SHOULDER, peak=TITLE_PEAK):
    """The darkening behind the words, as a float array in 0..1.

    Exposed as a function so a test can measure the profile itself. Recovered from a finished frame it is
    quantised to 1/255 and buried under the letters' own shadows, which is why the first seam test could not
    tell a smooth shoulder from a rectangle with a falloff hung on it.
    """
    xs = np.arange(W)[None, :]
    ys = np.arange(H)[:, None]
    fx = np.clip((1.0 - np.abs(xs - cx) / hx) / shoulder, 0.0, 1.0)
    fy = np.clip((1.0 - np.abs(ys - cy) / hy) / shoulder, 0.0, 1.0)
    fx = fx * fx * (3 - 2 * fx)          # smoothstep: zero slope at both ends, so no edge and no kink
    fy = fy * fy * (3 - 2 * fy)
    return peak * fy * fx


def cover_path(video_path: str) -> str:
    base, _ = os.path.splitext(video_path)
    return base + ".cover.png"


def render_cover(project, out_png: str, aspect: str = "") -> str:
    from PIL import ImageDraw
    from .render import SceneRenderer, ASPECTS, PALETTES
    from .text import draw_text
    from ..core.project import Scene
    W, H = ASPECTS.get(aspect or project.aspect, ASPECTS["16:9"])
    first = project.scenes[0] if project.scenes else Scene()
    title = (project.title or first.title or project.idea or "").strip()
    r = SceneRenderer(W, H, project.lang)
    r.logo_path = project.logo_path
    _, _, accent = PALETTES[first.style % len(PALETTES)]
    img = (first.image_path and r._picture(first.image_path, 0.0, 6.0)) or r._bg(first.style, 0.0, 6.0)
    img = img.convert("RGBA")
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    # a light vignette at the top and bottom edges: the frame is a photograph, so this is a hint of
    # shading, not a wash. It used to reach 43% alpha and helped turn the picture into a dark rectangle.
    for k in range(24):
        a = int(48 * (1 - k / 24) ** 2)
        d.rectangle((0, k * H // 48, W, (k + 1) * H // 48), fill=(0, 0, 0, a))
        d.rectangle((0, H - (k + 1) * H // 48, W, H - k * H // 48), fill=(0, 0, 0, a))
    img = Image.alpha_composite(img, lay)
    max_w = int(W * 0.84)
    f, lines = r._lines(title, int(min(W, H) * 0.14), "bold", max_w, 4)
    lh = f.size * 1.3
    # Lay the title out once on its own sheet and measure the ink: line boxes differ between Arabic and
    # Latin lines, so the bar and the centring go by where the letters really are, not by the boxes.
    sheet = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(sheet)
    for li, (ls, lw) in enumerate(lines):
        draw_text(sd, ((W - lw) / 2, H * 0.1 + li * lh), ls, f, 255)
    rows = np.where(np.asarray(sheet).max(axis=1) > 128)[0]
    if not len(rows):
        # a project whose title is empty: the picture, its edge darkening and the logo are the cover.
        # This used to raise on rows.min(), so blanking the title field crashed the cover render.
        if project.logo_path:
            lg = r._logo(project.logo_path)
            if lg is not None:
                m = int(W * 0.04)
                img.alpha_composite(lg, (W - lg.width - m, m) if not r.rtl else (m, m))
        os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
        with atomic.staging(out_png) as part:
            img.convert("RGB").save(part)
        return out_png
    ink_top, ink_bottom = int(rows.min()), int(rows.max())
    gap = max(10, int(f.size * 0.22))
    bar_h = max(6, int(f.size * 0.08))
    dy = (H - (ink_bottom - ink_top + gap + bar_h)) / 2 - ink_top
    if first.image_path:
        # Over a photograph the words need darkening, but only where the words are: a gradient that is
        # strong behind the ink and gone a font-size or so outside it leaves the rest of the picture at its
        # own brightness. The flat panel this replaces covered the whole block at 78% and read as a dark
        # rectangle with shapes in it.
        pad = int(f.size * 0.25)
        fall = max(8, int(f.size * TITLE_FALL))
        widest_line = max(lw for _, lw in lines)
        cx = W * 0.5
        cy = (int(ink_top + dy) + int(ink_bottom + dy + gap + bar_h)) / 2
        hx = widest_line / 2 + pad + fall
        hy = ((ink_bottom + dy + gap + bar_h) - (ink_top + dy)) / 2 + pad + fall
        # A smooth shoulder on both axes, not a rectangle with a falloff hung on it: the first version was
        # flat inside a rectangle and decayed outside, and the rectangle's own edges showed against the
        # photograph as a box of darkening.
        alpha = (title_darkening(W, H, cx, cy, hx, hy) * 255).astype(np.uint8)
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        dark.putalpha(Image.fromarray(alpha, mode="L"))
        img = Image.alpha_composite(img, dark)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for li, (ls, lw) in enumerate(lines):
        yy = H * 0.1 + li * lh + dy
        x = (W - lw) / 2
        draw_text(d, (x + 3, yy + 4), ls, f, (0, 0, 0, 150))
        draw_text(d, (x, yy), ls, f, (255, 255, 255, 255))
    bw = min(max_w, max(lw for _, lw in lines))
    by = ink_bottom + dy + gap
    d.rounded_rectangle(((W - bw) / 2, by, (W + bw) / 2, by + bar_h), 4, fill=accent + (255,))
    img = Image.alpha_composite(img, lay)
    if project.logo_path:
        lg = r._logo(project.logo_path)
        if lg is not None:
            m = int(W * 0.04)
            img.alpha_composite(lg, (W - lg.width - m, m) if not r.rtl else (m, m))
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    with atomic.staging(out_png) as part:
        img.convert("RGB").save(part)
    return out_png
