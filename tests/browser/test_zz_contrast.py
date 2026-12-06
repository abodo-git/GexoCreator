import io
import pytest
from PIL import Image
from .harness import seed_project
from .linecheck import is_text_node


def _lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


@pytest.mark.parametrize("w,h", [(1440, 900)])
def test_probe(app_factory, w, h):
    a = app_factory(seed=lambda home: seed_project(home, title="Fold project", with_video=True),
                    size={"width": w, "height": h})
    a.click_label("Fold project")
    a.page.wait_for_timeout(1500)
    a.scroll_to_bottom()
    a.page.wait_for_timeout(900)
    im = Image.open(io.BytesIO(a.page.screenshot())).convert("RGB")
    px = im.load()
    for n in a.nodes():
        lab = n["label"]
        if not lab or n["w"] < 10 or n["h"] < 6:
            continue
        if not (is_text_node(n) or n["role"] in ("textbox", "switch", "")):
            continue
        x0, y0 = max(n["x"], 0), max(n["y"], 0)
        x1, y1 = min(n["x"] + n["w"], im.width), min(n["y"] + n["h"], im.height)
        if x1 - x0 < 6 or y1 - y0 < 4:
            continue
        counts = {}
        for x in range(x0, x1):
            for y in range(y0, y1):
                c = px[x, y][:3]
                counts[c] = counts.get(c, 0) + 1
        bg = max(counts, key=counts.get)
        ink = max(counts, key=lambda c: abs(_lum(c) - _lum(bg)))
        diff = sum(v for c, v in counts.items() if abs(_lum(c) - _lum(bg)) > 0.02)
        la, lb = _lum(ink), _lum(bg)
        ratio = (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
        print(f"{n['role'] or 'text':10s} leaf={is_text_node(n)!s:5s} {ratio:5.2f}:1 glyphpx={diff:4d} {lab[:52]!r}")
