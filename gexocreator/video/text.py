"""Font lookup and RTL text shaping."""
import os, glob
from PIL import ImageFont

_HERE = os.path.dirname(os.path.abspath(__file__))
_ASSETS = os.path.join(_HERE, "..", "..", "assets", "fonts")
_LATIN = {"regular": ["NotoSans-Regular.ttf", "DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"],
          "bold": ["NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"]}
_CANDS = {
    "regular": ["NotoSansArabic-Regular.ttf", "NotoSansArabic[wdth,wght].ttf", "NotoNaskhArabic-Regular.ttf",
                "DejaVuSans.ttf", "arial.ttf", "Arial.ttf"],
    "bold": ["NotoSansArabic-Bold.ttf", "NotoSansArabic-SemiBold.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"],
}
_SEARCH = [_ASSETS, "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
           "C:\\Windows\\Fonts", "/Library/Fonts", "/System/Library/Fonts"]
_cache = {}


def find_font(weight="regular", arabic=True):
    for name in (_CANDS if arabic else _LATIN)[weight]:
        for base in _SEARCH:
            hits = glob.glob(os.path.join(base, "**", name), recursive=True)
            if hits:
                return hits[0]
    raise FileNotFoundError("no usable font; place NotoSansArabic-Regular.ttf in assets/fonts")


def font(size, weight="regular", sample=""):
    """Pick an Arabic-capable face only when the text needs it (Noto Sans Arabic has no Latin glyphs)."""
    ar = has_arabic(sample)
    k = (size, weight, ar)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(find_font(weight, ar), size, layout_engine=ImageFont.Layout.BASIC)
    return _cache[k]


def has_arabic(s):
    return any("\u0600" <= c <= "\u06ff" for c in s)


def shape(s):
    """Return display-ready string for a single word/line (visual order, joined glyphs)."""
    if not has_arabic(s):
        return s
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(s))
