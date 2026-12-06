"""Cover image: the still a platform shows before the video plays.

Drawn by the same renderer as the video (same palette, picture, logo, RTL and wrapping rules) from the
first scene's style, so a cover always looks like the video it belongs to. No account or network."""
from __future__ import annotations
import os
import numpy as np
from PIL import Image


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
    # darken the edges so the title is readable over any picture
    for k in range(40):
        a = int(110 * (1 - k / 40) ** 2)
        d.rectangle((0, k * H // 80, W, (k + 1) * H // 80), fill=(0, 0, 0, a))
        d.rectangle((0, H - (k + 1) * H // 80, W, H - k * H // 80), fill=(0, 0, 0, a))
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
        img.convert("RGB").save(out_png)
        return out_png
    ink_top, ink_bottom = int(rows.min()), int(rows.max())
    gap = max(10, int(f.size * 0.22))
    bar_h = max(6, int(f.size * 0.08))
    dy = (H - (ink_bottom - ink_top + gap + bar_h)) / 2 - ink_top
    if first.image_path:
        # over a photograph the title needs its own dark panel: a bright or busy picture left white text at
        # about 2:1 contrast with only the edge darkening
        from PIL import ImageFilter
        pad = int(f.size * 0.6)
        x0, x1 = max(0, int(W * 0.5 - max(lw for _, lw in lines) / 2) - pad), min(W, int(W * 0.5 + max(lw for _, lw in lines) / 2) + pad)
        y0, y1 = int(ink_top + dy) - pad, int(ink_bottom + dy + gap + bar_h) + pad
        panel = Image.new("L", (W, H), 0)
        ImageDraw.Draw(panel).rounded_rectangle((x0, y0, x1, y1), int(f.size * 0.4), fill=200)
        panel = panel.filter(ImageFilter.GaussianBlur(f.size * 0.25))
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        dark.putalpha(panel)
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
    img.convert("RGB").save(out_png)
    return out_png
