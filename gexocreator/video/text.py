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


_LATIN_CHARS = set("()[]{}$@#&+=/\\<>~^*_|\"'`%")


def needs_latin_face(c):
    """Characters the Arabic face has no glyph for (it draws a box): Latin letters and the symbols
    that sit next to them. Digits, spaces and the shared punctuation stay in the surrounding face."""
    return (c.isascii() and c.isalpha()) or c in _LATIN_CHARS


class MixedFont:
    """An Arabic face that borrows the Latin face for Latin runs, so 'Notion' or '(2 L)' inside an
    Arabic line is drawn instead of coming out as boxes. Same size and baseline for both."""

    def __init__(self, arabic, latin):
        self.arabic, self.latin = arabic, latin
        self.size, self.path = arabic.size, arabic.path

    def runs(self, text):
        out = []
        for c in text:
            f = self.latin if needs_latin_face(c) else self.arabic
            if out and out[-1][0] is f:
                out[-1][1].append(c)
            else:
                out.append((f, [c]))
        return [(f, "".join(cs)) for f, cs in out]

    def getlength(self, text):
        return sum(f.getlength(t) for f, t in self.runs(text))

    def draw(self, d, xy, text, fill):
        x, y = xy
        base = y + self.arabic.getmetrics()[0]       # draw on one baseline: the two faces differ in ascent
        for f, t in self.runs(text):
            d.text((x, base), t, font=f, fill=fill, anchor="ls")
            x += f.getlength(t)

    def bbox(self, d, text):
        base = self.arabic.getmetrics()[0]
        boxes = [d.textbbox((0, base), t, font=f, anchor="ls") for f, t in self.runs(text)] or [(0, 0, 0, 0)]
        return (0, min(b[1] for b in boxes), self.getlength(text), max(b[3] for b in boxes))


def draw_text(d, xy, text, f, fill):
    """d.text that works for a plain face and for a MixedFont."""
    if isinstance(f, MixedFont):
        f.draw(d, xy, text, fill)
    else:
        d.text(xy, text, font=f, fill=fill)


def text_bbox(d, text, f):
    return f.bbox(d, text) if isinstance(f, MixedFont) else d.textbbox((0, 0), text, font=f)


def font(size, weight="regular", sample=""):
    """Pick an Arabic-capable face only when the text needs it; Latin runs inside Arabic text borrow
    the Latin face (Noto Sans Arabic has no Latin glyphs)."""
    ar = has_arabic(sample)
    k = (size, weight, ar)
    if k not in _cache:
        face = ImageFont.truetype(find_font(weight, ar), size, layout_engine=ImageFont.Layout.BASIC)
        if ar:
            latin = ImageFont.truetype(find_font(weight, False), size, layout_engine=ImageFont.Layout.BASIC)
            face = MixedFont(face, latin)
        _cache[k] = face
    return _cache[k]


def has_arabic(s):
    return any("\u0600" <= c <= "\u06ff" for c in s)


def shape(s, rtl=False):
    """Return display-ready string for a single word/line (visual order, joined glyphs).
    rtl=True makes the line's base direction right-to-left whatever its first letter is: in an
    Arabic project a line that opens with a Latin word still reads from the right."""
    if not has_arabic(s):
        return s
    import arabic_reshaper
    from bidi.algorithm import get_display
    import re
    # A Latin token that starts with a digit ("2-minute") would split at its hyphen: the hyphen is
    # neutral between a number and a letter, so it takes the right-to-left direction. A left-to-right mark
    # in front makes the whole token one left-to-right run. The mark is removed again after reordering.
    s = re.sub(r"(?<![A-Za-z0-9\u200e])(?=[0-9][A-Za-z0-9\-]*[A-Za-z])[0-9][A-Za-z0-9\-]*", lambda m: "\u200e" + m.group(0), s)
    # A bracket pair around a Latin phrase must stay one left-to-right unit: python-bidi leaves the closing
    # bracket at the line end as a lone right-to-left neutral and mirrors it to the wrong side.
    s = re.sub(r"([(\[{])([^()\[\]{}\u0600-\u06ff]*[A-Za-z][^()\[\]{}\u0600-\u06ff]*)([)\]}])", "\u200e\\1\\2\\3\u200e", s)
    # A pair split by line wrapping leaves a lone bracket next to a Latin word. Keep it with that word.
    for o, c in ("()", "[]", "{}"):
        if o in s and c not in s:
            s = re.sub(r"(?<!\u200e)(" + re.escape(o) + r")(?=\u200e?[A-Za-z0-9])", "\u200e\\1", s)
        if c in s and o not in s:
            s = re.sub(r"(?<=[A-Za-z0-9])(" + re.escape(c) + r")", "\\1\u200e", s)
    out = get_display(arabic_reshaper.reshape(s), base_dir="R" if rtl else None)
    return out.replace("\u200e", "")
