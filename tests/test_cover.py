"""The cover still, measured on its pixels: centred, the bar a steady gap under the letters, inside the
margins, one per video, and copied into every export pack."""
import os
import numpy as np
import pytest
from PIL import Image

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
