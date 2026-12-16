"""Scene renderer and ffmpeg encoder."""
from __future__ import annotations
import logging, math, os, shutil, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw
from . import sfx
from .text import font, shape, has_arabic, draw_text, text_bbox

log = logging.getLogger(__name__)

# a title gives up at most this much of its size to get a better line break; past it, the break is what
# has to change. A quiet 11% shrink on a whole cover is the sort of thing that should leave a line in the log.
MAX_BALANCE_SHRINK = 0.08

# words that cannot carry the end of a caption: they attach to what follows them
FUNCTION_WORDS = {
    "en": set("the a an of to in on at for with from by as and or but nor my your his her its our "
              "their this that these those is are was were be been being will would can could should "
              "have has had do does did not no".split()),
    "ar": {"في", "من", "إلى", "على", "عن", "مع", "و", "أو", "ثم", "لكن", "بل", "قد", "هذا", "هذه",
           "ذلك", "تلك", "التي", "الذي", "كان", "كانت", "هو", "هي", "ما", "لا", "أن", "إن",
           "يجب", "ينبغي", "يمكن", "سوف", "لم", "لن"},
}
# A line may not end on a word that is bound to the word after it: the break turns one phrase into two
# half-phrases. "القوة الهادئة" / "للنشر يوم" / "الجمعة" is not an ugly rag, it is wrong - "للنشر يوم" on its
# own says nothing. Same rule in both languages, because it is the same mistake.
BOUND_EN = set("of the a an and or to in for with on at by from as but nor than that which".split())
BOUND_AR = {"في", "من", "إلى", "على", "عن", "مع", "و", "أو", "ثم", "لكن", "بل", "لا", "ما", "أن", "إن",
            "قد", "لم", "لن", "هذا", "هذه", "ذلك", "تلك", "التي", "الذي", "كل", "بين", "عند"}
AR_ARTICLE = "ال"


def _bare(word: str) -> str:
    return word.strip('"\'»)”,،.؟!?:;()[]«').lower()


def bound_break(words, i: int, rtl: bool) -> bool:
    """True when a line may not end between words[i-1] and words[i].

    Arabic adds two rules the parent sentence needs: a word that is a preposition, a conjunction or a
    single-letter particle carries nothing on its own, and a bare noun followed by a definite one is one
    construct (idafa) - "يوم" + "الجمعة" is a single phrase and splitting it is an error, not a preference.
    """
    if i <= 0 or i >= len(words):
        return False
    a, b = _bare(words[i - 1]), _bare(words[i])
    if not a or not b:
        return False
    if not rtl:
        return a in BOUND_EN
    if len(a) == 1 or a in BOUND_AR:
        return True
    return not a.startswith(AR_ARTICLE) and b.startswith(AR_ARTICLE)


FPS = 24
LEAD, TAIL, TRANS = 0.35, 0.5, 0.6
DUCK = 0.5          # the bed's gain under narration (about -6 dB)
ASPECTS = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1024, 1024), "4:5": (1080, 1350), "2:3": (1000, 1500)}
PALETTES = [((18, 24, 48), (52, 34, 110), (255, 196, 61)),
            ((8, 48, 56), (14, 100, 110), (255, 120, 90)),
            ((40, 16, 44), (120, 30, 80), (120, 220, 255)),
            ((14, 30, 20), (30, 90, 60), (255, 230, 120)),
            ((24, 24, 28), (70, 70, 90), (90, 220, 170))]


def scene_len(sc):
    """Seconds a scene occupies: narration (at least 1.5), lead-in, tail, and the user's pause."""
    return max(1.5, sc.duration) + LEAD + TAIL + max(0.0, min(10.0, float(getattr(sc, "pause", 0.0) or 0.0)))


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def mix_ease(p):
    """Smoothstep: the mix of two frames at p, symmetric about the midpoint. `ease` is a cubic ease-out,
    which is right for something arriving (a title sliding in) and wrong for a dissolve: it is 87% done at
    the midpoint and spends the second half travelling the last 13%, which reads as a cut and a settle."""
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def _gradient(w, h, c1, c2):
    y = np.linspace(0, 1, h)[:, None, None]
    x = np.linspace(0, 1, w)[None, :, None]
    m = (0.65 * y + 0.35 * x)
    a, b = np.array(c1, float), np.array(c2, float)
    return (a + (b - a) * m).astype(np.uint8)


class SceneRenderer:
    def __init__(self, W, H, lang):
        self.W, self.H, self.lang = W, H, lang
        self.rtl = lang == "ar"
        self.bg = {}

    def _picture(self, path, t, dur):
        """Cover-fit picture with slow zoom, darkened for text contrast. None if unreadable."""
        key = ("pic", path)
        if key not in self.bg:
            try:
                im = Image.open(path).convert("RGB")
            except Exception:
                self.bg[key] = None
                return None
            W, H = self.W, self.H
            sc = max(W * 1.15 / im.width, H * 1.15 / im.height)
            self.bg[key] = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
        im = self.bg[key]
        if im is None:
            return None
        W, H = self.W, self.H
        z = 1 + 0.06 * min(1.0, t / max(dur, 0.1))
        cw, ch = int(W / z * 1.0), int(H / z * 1.0)
        l, tp = (im.width - cw) // 2, (im.height - ch) // 2
        out = im.crop((l, tp, l + cw, tp + ch)).resize((W, H), Image.BILINEAR)
        return Image.blend(out, Image.new("RGB", (W, H), (8, 8, 16)), 0.55).convert("RGBA")

    def _logo(self, path):
        key = ("logo", path)
        if key not in self.bg:
            try:
                im = Image.open(path).convert("RGBA")
                h = int(self.H * 0.07)
                im = im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS)
                a = im.getchannel("A").point(lambda v: int(v * 0.85)); im.putalpha(a)
                self.bg[key] = im
            except Exception:
                self.bg[key] = None
        return self.bg[key]

    def _bg(self, style, t, dur):
        W, H = self.W, self.H
        if style not in self.bg:
            c1, c2, _ = PALETTES[style % len(PALETTES)]
            self.bg[style] = _gradient(int(W * 1.2), int(H * 1.2), c1, c2)
        g = self.bg[style]
        p = t / max(dur, 0.1)
        ox = int((g.shape[1] - W) * (0.2 + 0.6 * p))
        oy = int((g.shape[0] - H) * (0.2 + 0.4 * p))
        return Image.fromarray(np.ascontiguousarray(g[oy:oy + H, ox:ox + W])).convert("RGBA")

    def _fit(self, text, size, weight, max_w):
        f = font(size, weight, text)
        s = shape(text, self.rtl)
        while f.getlength(s) > max_w and size > 18:
            size -= 2
            f = font(size, weight, text)
        return f, s

    def _wl(self, f, w):
        return font(f.size, "bold" if "Bold" in str(f.path) else "regular", w).getlength(shape(w))

    def _wrap(self, words, f, max_w, phrase_safe=True):
        """Greedy fill, with the one rule greedy filling cannot express.

        A line may not end where `bound_break` says the next word belongs to this one: a preposition, a
        conjunction or a single-letter particle carries nothing on its own, and a bare noun followed by a
        definite one is one construct. Measured 2026-12-11 on an eighteen-word Arabic chunk at 720x1280, the
        greedy wrap ended lines on "يوم" before "الجمعة", "مع" before "الاصدقاء", "في" before "القاهرة" and
        "على" before "الشاطئ" at every width tried - and that is what a caption used, because the balanced
        pass gives up on any chunk over fourteen words. The cover path had the rule; the captions did not.

        `phrase_safe=False` is the plain greedy fill, for a caller that would rather break a phrase than
        grow the pill past its cap."""
        lines, start = [], 0
        while start < len(words):
            end = start + 1
            while end < len(words):
                trial = words[start:end + 1]
                width = sum(self._wl(f, x) for x in trial) + f.getlength(" ") * (len(trial) - 1)
                if width > max_w:
                    break
                end += 1
            if phrase_safe:
                while end > start + 1 and bound_break(words, end, self.rtl):
                    end -= 1
            lines.append(words[start:end])
            start = end
        return lines

    def _balanced_caption(self, words, f, max_w, k):
        """Split one caption chunk into k lines of nearly equal width, or None to keep the greedy wrap.

        Greedy filling leaves the last line with whatever did not fit, so a caption can read
        "This scene explains one part of" / "three": nothing is clipped and nothing collides, but a viewer
        reads a one-word line as a mistake. Among the splits into the same number of lines that fit the
        frame, this keeps the one with no widow (a last line under half the widest, or a single word when
        the chunk could have given it company), no line that ends on a word the next line needs, and then
        the smallest spread between the widest and the narrowest line. Returns word lists, in order, so the
        karaoke highlight keeps walking the chunk from its first word to its last; None when no such split
        exists, and the caller keeps the greedy wrap rather than growing the pill."""
        n = len(words)
        if k < 2 or n < k or n > 14:
            return None
        widths = {}
        def line_w(i, j):
            if (i, j) not in widths:
                widths[(i, j)] = f.getlength(shape(" ".join(words[i:j]), self.rtl))
            return widths[(i, j)]
        best = None
        for mask in range(1 << (n - 1)):
            cuts = [0] + [j + 1 for j in range(n - 1) if mask >> j & 1] + [n]
            if len(cuts) - 1 != k:
                continue
            ws = [line_w(cuts[i], cuts[i + 1]) for i in range(k)]
            if max(ws) > max_w:
                continue
            if any(bound_break(words, c, self.rtl) for c in cuts[1:-1]):
                continue
            widest, thinnest = max(ws), min(ws)
            last_words = cuts[-1] - cuts[-2]
            widow = last_words < 2 or ws[-1] < 0.5 * widest
            score = (1 if widow else 0, round(widest - thinnest), round(widest))
            if best is None or score < best[0]:
                best = (score, cuts)
        if best is None or best[0][0]:
            return None                      # no widow-free split: leave the wrap alone
        cuts = best[1]
        return [words[cuts[i]:cuts[i + 1]] for i in range(k)]

    def _caption_lines(self, words, f, max_w, max_lines):
        """The caption's lines: a greedy wrap, then a balanced break when that wrap fits the cap.

        Balancing only ever redistributes the same words over the same number of lines, so it cannot make
        the pill taller than the cap or wider than the frame; when no widow-free split exists the greedy
        wrap stands. The words come back in their original order, so the karaoke highlight still walks the
        chunk from its first word to its last."""
        lines = self._wrap(words, f, max_w)
        if 1 < len(lines) <= max_lines:
            balanced = self._balanced_caption(words, f, max_w, len(lines))
            if balanced is not None:
                lines = balanced
        return lines

    def _motif(self, d, style, t, accent):
        """Per-style animated background motif (kept low-contrast so text stays readable)."""
        W, H = self.W, self.H
        c = accent + (30,)
        m = style % 5
        if m == 0:   # rotating rings
            cx, cy = W * 0.82, H * 0.2
            for k in range(3):
                r = min(W, H) * (0.10 + 0.07 * k)
                a0 = (t * 40 * (1 if k % 2 else -1)) % 360
                d.arc((cx - r, cy - r, cx + r, cy + r), a0, a0 + 250, fill=c, width=max(3, int(H * 0.006)))
        elif m == 1:  # rising bubbles
            for k in range(9):
                x = W * ((k * 0.137 + 0.05) % 1)
                y = H * (1.1 - ((t * 0.08 + k * 0.11) % 1.2))
                r = min(W, H) * (0.012 + 0.008 * (k % 3))
                d.ellipse((x - r, y - r, x + r, y + r), outline=c, width=3)
        elif m == 2:  # sliding diagonal stripes
            off = (t * 30) % 80
            for k in range(-4, int(W / 80) + 6):
                x = k * 80 + off
                d.line((x, H, x + H * 0.4, H * 0.55), fill=accent + (18,), width=int(max(6, W * 0.012)))
        elif m == 3:  # grid of pulsing dots
            for i in range(8):
                for j in range(4):
                    pulse = 0.5 + 0.5 * math.sin(t * 2 + i * 0.6 + j)
                    r = 3 + 4 * pulse
                    x, y = W * (0.06 + i * 0.04), H * (0.78 + j * 0.04)
                    d.ellipse((x - r, y - r, x + r, y + r), fill=accent + (int(30 + 50 * pulse),))
        else:        # orbiting dot on a ring
            cx, cy, r = W * 0.15, H * 0.82, min(W, H) * 0.09
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=c, width=3)
            a = t * 2.2
            d.ellipse((cx + r * math.cos(a) - 9, cy + r * math.sin(a) - 9, cx + r * math.cos(a) + 9, cy + r * math.sin(a) + 9), fill=accent + (110,))

    def _balanced(self, words, f, max_w, max_lines):
        """Break the words into lines of nearly equal width, in as few lines as fit.

        Greedy filling leaves the last line with whatever did not fit: "Fewer tools, ship" / "early" splits
        a verb from its adverb and leaves one word alone. Among the splits that fit, this keeps the one with
        the smallest spread between its widest and its narrowest line. Minimising the widest line alone had
        no opinion about a short line in the middle: the Arabic long title at 2:3 came out 716 / 346 / 640,
        a stub of a word floating between air on both sides, which reads worse in Arabic than in Latin
        because the eye is following a joined line. A split whose last line is under half the widest is
        still rejected as a widow, and the fewest lines that fit max_w still win. A break that would end a
        line on a word the next line needs (bound_break) is refused across every line count, because that is
        wrong rather than ugly. Word-pair widths are computed once. Returns (lines, widest) or
        (None, widest) when even the evenest split is too wide."""
        n = len(words)
        if n > 14:
            return None, 0.0                # too many splits to enumerate; the caller falls back to greedy
        Wd = [[0.0] * (n + 1) for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n + 1):
                Wd[i][j] = f.getlength(shape(" ".join(words[i:j]), self.rtl))
        fit, unb, any_ = {}, {}, {}     # splits that fit: phrase-safe, and all of them (fit = the fallback)
        for mask in range(1 << (n - 1)):
            cuts = [0] + [j + 1 for j in range(n - 1) if mask >> j & 1] + [n]
            k = len(cuts) - 1
            if k > max_lines:
                continue
            widths = [Wd[cuts[i]][cuts[i + 1]] for i in range(k)]
            widest, thinnest = max(widths), min(widths)
            widow = k > 1 and widths[-1] < 0.5 * widest
            bound = any(bound_break(words, c, self.rtl) for c in cuts[1:-1])
            rough = (1 if (bound or widow) else 0, round(widest))
            if k not in fit or rough < fit[k][0]:
                fit[k] = (rough, cuts, widest)
            if widest <= max_w:            # the best-looking break among those that actually fit
                # a short line in the middle is a hole in the block, so it is scored below a widow:
                # 716 / 346 / 640 read badly however even the other two lines are
                stub = k > 2 and min(widths[1:-1]) < 0.6 * widest
                score = (1 if widow else 0, 1 if stub else 0, round(widest - thinnest), round(widest))
                if k not in any_ or score < any_[k][0]:
                    any_[k] = (score, cuts, widest)
                if not bound and (k not in unb or score < unb[k][0]):
                    unb[k] = (score, cuts, widest)
        # A break that splits a phrase is wrong, not ugly, so it is a gate across every line count: the
        # fewest lines win among the phrase-safe splits, and only a title with no phrase-safe split at all
        # falls back to one that splits a phrase.
        for table in (unb, any_):
            for k in range(1, min(max_lines, n) + 1):
                if k in table:
                    cuts = table[k][1]
                    return [" ".join(words[cuts[i]:cuts[i + 1]]) for i in range(k)], table[k][2]
        # nothing fits: hand back the narrowest widest line over every split, phrase-safe or not, so the
        # caller's shrink step has a number to shrink against instead of dropping to greedy at full size
        narrowest = min((v[2] for v in fit.values()), default=0.0)
        return None, narrowest

    def _lines(self, text, size, weight, max_w, max_lines):
        """Wrap text; shrink the font until it fits max_lines. Returns (font, [(display_line, width)]).

        The font gives up only as much size as the width demands, and it will trade a few percent of size
        for a line: "Fewer tools," is half a percent too wide for two lines at 9:16, and losing that is a
        better trade than stacking three lines with one word on the first."""
        words = text.split() or [""]

        def at(sz):
            f = font(sz, weight, text)
            lines, widest = self._balanced(words, f, max_w, max_lines)
            if lines is None:
                greedy, cur = [], []
                for w in words:
                    trial = " ".join(cur + [w])
                    if cur and f.getlength(shape(trial, self.rtl)) > max_w:
                        greedy.append(" ".join(cur)); cur = [w]
                    else:
                        cur.append(w)
                greedy.append(" ".join(cur))
                lines = greedy
            ok = len(lines) <= max_lines and all(f.getlength(shape(x, self.rtl)) <= max_w for x in lines)
            return f, lines, ok, widest

        cache = {}

        def ev(sz):
            if sz not in cache:
                cache[sz] = at(sz)
            return cache[sz]

        lo = max(16, int(size * (1 - MAX_BALANCE_SHRINK)))
        k_hi = len(ev(size)[1]) if ev(size)[2] else 99
        k_lo = len(ev(lo)[1]) if ev(lo)[2] else 99
        if k_lo < k_hi:                       # a slightly smaller font buys a whole line
            a, b = lo, size
            while a < b - 1:
                mid = (a + b) // 2
                if (len(ev(mid)[1]) if ev(mid)[2] else 99) <= k_lo:
                    a = mid
                else:
                    b = mid
            sz = a
        else:
            sz = size
        f, lines, ok, widest = ev(sz)
        if not ok and widest > 0:
            # one analytic step: the widths scale with the font size, so this lands on the largest size
            # that fits the evenest split; the loop below only catches rounding
            sz = max(16, int(sz * max_w / widest) - 1)
            if sz < lo:
                # the text does not fit at the balance bound, so it goes smaller: running ink off the
                # frame is the worse defect. Loud, because this is the case the bound exists to catch.
                log.warning("title shrunk %.0f%% (%.0f -> %d px) to stay inside %d px, past the %.0f%% "
                            "balance bound: %r", 100 * (1 - sz / size), size, sz, max_w,
                            100 * MAX_BALANCE_SHRINK, text[:60])
            for _ in range(6):
                f, lines, ok, widest = ev(sz)
                if ok or sz <= 16:
                    break
                sz = max(16, sz - 2)
        elif sz < size:
            log.info("title set at %.1f%% of its size for a better break (%d -> %d px): %r",
                     100 * sz / size, size, sz, text[:60])
        return f, [(shape(x, self.rtl), f.getlength(shape(x, self.rtl))) for x in lines]

    def layout(self, scene):
        key = (scene.title, tuple(scene.bullets))
        if getattr(self, "_lk", None) == key:
            return self._lv
        # a title that fills two lines can leave the bullets no room (a square frame, an Arabic title
        # with its tall line box): the title gives up size in steps before the bullets drop below a
        # readable size or the gaps collapse
        for tscale in (1.0, 0.88, 0.78, 0.7):
            lay, fits = self._layout_at(scene, tscale)
            if fits:
                break
        self._lk, self._lv = key, lay
        return lay

    def _layout_at(self, scene, tscale):
        W, H = self.W, self.H
        max_w = W - 2 * int(W * 0.08)
        tf, tl = self._lines(scene.title, int(min(H * 0.085, W * 0.1) * tscale), "bold", max_w, 2)
        # the accent rule sits below the title's ink, not below its em box: Arabic descenders
        # (ي ج ن) hang far enough to be crossed by a rule placed on the box edge
        probe = ImageDraw.Draw(Image.new("RGB", (4, 4)))
        ink = max(text_bbox(probe, ls, tf)[3] for ls, _ in tl)
        # the first line's ink starts below its em box (internal leading): the eye centres the ink,
        # so the block is centred by where the title's ink begins, not by where its box begins
        title_off = min(text_bbox(probe, ls, tf)[1] for ls, _ in tl)
        title_h = (len(tl) - 1) * tf.size * 1.25 + ink
        cap_lh = int(min(H * 0.052, W * 0.058)) * 1.35
        cap_top = H * 0.86 - (3 if H > W else 2) * cap_lh - 24
        top = H * 0.10
        bot = cap_top - H * 0.04
        gap = H * 0.05                       # the same gap under the rule and under the last bullet
        title_total = title_h + tf.size * 0.18 + 6      # title ink, its shadow gap, the accent rule
        mh_max = H * (0.20 if W > H else 0.16)
        # how tall this scene's bars really get: the box is sized to the narration, so a quiet
        # line does not leave air between the last bullet and the bars that the eye reads as a hole
        v_max = 1.0
        if scene.audio_path and os.path.exists(scene.audio_path):
            try:
                samples = read_wav(scene.audio_path)
                dur = scene.duration or (len(samples) / sfx.SR)
                peaks = sorted(spectrum_bars(samples, dur * k / 24.0).max() for k in range(1, 24))
                # the box is sized to a typical frame, not the loudest one: a box built for the peak
                # leaves air above the bars in every other frame, which the eye reads as a hole
                v_max = max(0.25, min(1.0, peaks[len(peaks) // 2] if peaks else 1.0))
            except Exception:
                v_max = 1.0
        room = bot - top - title_off      # the band, less the air the title's own box keeps above its ink
        bsize = int(min(H * 0.05, W * 0.052))
        # one rule for every scene, whatever the bullet count: title, rule, bullets and bars are a
        # single block, the bars hang a fixed gap under the last bullet, and the block is centred in
        # the band above the caption. Two bullets used to leave a hole where the bars stayed anchored.
        while True:
            blocks, y = [], 0.0
            for b in scene.bullets[:3]:
                dot = int(bsize * 0.28)
                bf, bl = self._lines(b, bsize, "regular", max_w - dot * 3, 2)
                blocks.append((bf, bl, max(w for _, w in bl), dot))
                y += len(bl) * bf.size * 1.3 + bf.size * 0.6
            # the last bullet's own line spacing is not part of the gap the eye sees, so the
            # measured gap starts at its ink, not at the end of its advance
            ink = y - 0.9 * blocks[-1][0].size if blocks else 0.0
            mh = mh_max
            bar_h = 6 + v_max * mh
            block_h = title_total + (gap if blocks else 0) + ink + gap + 1.35 * bar_h
            if block_h > room:
                # the bars are decoration: they give up height before the words give up their size
                mh = max(H * 0.05, mh_max - (block_h - room) / (1.35 * v_max))
                bar_h = 6 + v_max * mh
                block_h = title_total + (gap if blocks else 0) + ink + gap + 1.35 * bar_h
            if block_h <= room or bsize <= 20:
                break
            bsize -= 2
        if block_h > room:
            # a last few pixels: the two gaps give them up, so the words keep their size
            gap = max(H * 0.03, gap - (block_h - room) / 2)
            block_h = title_total + (gap if blocks else 0) + ink + gap + 1.35 * bar_h
        ty = int(top + max(0.0, (room - block_h) / 2))
        y = ty + title_total + gap
        placed, dot_ys = [], []
        for bf, bl, bw, dot in blocks:
            # the dot is centred on the first line's ink, not on its em box: Arabic ink sits far lower in
            # the box than Latin, so one fixed offset floated the dot above every Arabic line
            ink = text_bbox(probe, bl[0][0], bf)
            placed.append((bf, bl, bw, y, dot))
            dot_ys.append(y + ink[1] + (ink[3] - ink[1] - dot) / 2)
            y += len(bl) * bf.size * 1.3 + bf.size * 0.6
        ink_end = y - 0.9 * placed[-1][0].size if placed else y
        base = ink_end + gap + bar_h
        # one shared column for every bullet, so short and long ones line up
        row_w = max((max((w for _, w in bl[1]), default=0) + bl[4] * 3 for bl in placed), default=0)
        fits = block_h <= room + 1 and bsize >= 24 and gap >= H * 0.05 - 1
        lay = {"tf": tf, "title": tl, "title_w": max(w for _, w in tl), "ty": ty, "title_h": title_h,
                    "title_off": title_off, "bullets": placed, "dot_y": dot_ys, "row_w": row_w, "bars": (base, mh), "bar_h": bar_h,
                    "band": (top, bot)}
        return lay, fits

    def _bullet_x0(self, row_w):
        """Left edge of the bullet column: the same x for every bullet on the slide."""
        return (self.W + row_w) / 2 if self.rtl else (self.W - row_w) / 2

    def frame(self, scene, t, dur, idx, accent_words=None, bars=None, progress=0.0, text_alpha=1.0,
              base=None, bg_only=False):
        """text_alpha scales every word on the frame (title, rule, bullets, captions) and nothing else, so a
        transition can move the words on their own while the background crossfades.

        `base` draws this scene's overlays over an image the caller has already mixed and skips its own
        background, and `bg_only` returns just the background and its motion - no words, bars, logo or
        captions. Together they let a transition mix two backgrounds and then lay one scene's words on the
        result at full strength, which no amount of text alpha can do."""
        W, H = self.W, self.H
        _, _, accent = PALETTES[scene.style % len(PALETTES)]
        if base is not None:
            img = base.convert("RGBA")
        else:
            img = (scene.image_path and self._picture(scene.image_path, t, dur)) or self._bg(scene.style, t, dur)
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            # drifting translucent circles
            for k in range(4):
                r = int(min(W, H) * (0.12 + 0.05 * k))
                cx = int(W * (0.15 + 0.22 * k) + math.sin(t * 0.7 + k * 1.7) * W * 0.04)
                cy = int(H * (0.25 + 0.15 * ((k * 3) % 4)) + math.cos(t * 0.5 + k) * H * 0.03)
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent + (22,))
            self._motif(d, scene.style, t, accent)
            img = Image.alpha_composite(img, lay)
        if bg_only:
            return img.convert("RGB")
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        margin = int(W * 0.08)
        max_w = W - 2 * margin
        L = self.layout(scene)
        # title: slide up + fade in
        a = ease(t / 0.6)
        tf = L["tf"]
        y = L["ty"] + (1 - a) * 40
        for li, (ls, lw) in enumerate(L["title"]):
            yy = y + li * tf.size * 1.25
            x = (W - lw) / 2
            draw_text(d, (x + 2, yy + 3), ls, tf, (0, 0, 0, int(120 * a * text_alpha)))
            draw_text(d, (x, yy), ls, tf, (255, 255, 255, int(255 * a * text_alpha)))
        ly = y + L["title_h"] + tf.size * 0.18
        bar_w = int(L["title_w"] * a)
        d.rounded_rectangle(((W - bar_w) / 2, ly, (W + bar_w) / 2, ly + 6), 3, fill=accent + (int(255 * text_alpha),))
        # bullets: staggered
        for i, blk in enumerate(L["bullets"]):
            ba = ease((t - 0.7 - i * 0.35) / 0.5)
            if ba <= 0:
                continue
            bf, lines, bw, yy, dot = blk
            dot_y = L["dot_y"][i]
            off = (1 - ba) * 60 * (1 if self.rtl else -1)
            x0 = self._bullet_x0(L["row_w"])
            if self.rtl:
                d.ellipse((x0 + off - dot * 2, dot_y, x0 + off - dot, dot_y + dot), fill=accent + (int(255 * ba * text_alpha),))
            else:
                d.ellipse((x0 + off, dot_y, x0 + off + dot, dot_y + dot), fill=accent + (int(255 * ba * text_alpha),))
            for li, (ls, lw) in enumerate(lines):
                ty = yy + li * bf.size * 1.3
                tx = (x0 + off - dot * 3 - lw) if self.rtl else (x0 + off + dot * 3)
                draw_text(d, (tx, ty), ls, bf, (255, 255, 255, int(235 * ba * text_alpha)))
        img = Image.alpha_composite(img, lay)
        # audio-reactive bars + progress line
        if bars is not None:
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
            n = len(bars); bw = W * 0.5 / n; base, mh = L["bars"]
            for k, v in enumerate(bars):
                x0 = W * 0.25 + k * bw; h = min(6 + v * mh, L["bar_h"])
                d.rounded_rectangle((x0 + bw * 0.15, base - h, x0 + bw * 0.85, base + h * 0.35), bw * 0.3, fill=accent + (int(90 + 140 * v),))
            img = Image.alpha_composite(img, lay)
        if progress:
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
            d.rectangle((0, H - 6, W * progress, H), fill=accent + (255,))
            img = Image.alpha_composite(img, lay)
        if getattr(self, "logo_path", ""):
            lg = self._logo(self.logo_path)
            if lg is not None:
                m = int(W * 0.03)
                img.alpha_composite(lg, (W - lg.width - m, m) if not self.rtl else (m, m))
        # captions
        if accent_words:
            img = self._captions(img, accent_words, t, accent, text_alpha)
        # progress hint: accent line at bottom
        return img.convert("RGB")

    def _caption_chunks(self, timed, max_words):
        """Group words into captions that break on sentence and clause boundaries, so a caption never
        opens mid-phrase. A clause that runs past max_words falls back to the word count."""
        if not timed:
            return []
        # the words belong in the key: one renderer draws every scene, and two scenes with the same word
        # count and the same scene length share their timings, so a key built from counts and times handed
        # the second scene the first scene's breaks
        key = (len(timed), max_words, timed[0][0], timed[-1][0], tuple(w for w, _, _ in timed))
        if getattr(self, "_ck", None) == key:
            return self._cv
        end_sentence, end_clause = ".؟!?…:۔", "،,;؛—"
        chunks, cur = [], []
        for i, (w, _, _) in enumerate(timed):
            cur.append(i)
            tail = (w.rstrip("\"')»”’") or w)[-1:]
            if tail in end_sentence or (tail in end_clause and len(cur) >= 3) or len(cur) >= max_words:
                chunks.append(cur); cur = []
        if cur:
            chunks.append(cur)
        # a one-word caption reads as a stub, so fold it into its neighbour when the result still fits
        merged = []
        for c in chunks:
            if merged and (len(merged[-1]) == 1 or len(c) == 1) and len(merged[-1]) + len(c) <= max_words:
                merged[-1] = merged[-1] + c
            else:
                merged.append(list(c))
        fw = FUNCTION_WORDS.get(self.lang, FUNCTION_WORDS["en"])
        # the fold above cannot help when the neighbour is already full, and then the tail still reads as a
        # stub: a six-word sentence in portrait splits 5+1. Pull one word forward from that full neighbour so
        # the last caption is a phrase. The neighbour keeps at least three words and must not hand over the
        # word that closes its sentence, so it can still carry its own break.
        for k in range(len(merged) - 1):
            a, b = merged[k], merged[k + 1]
            if len(b) != 1 or len(a) < 4:
                continue
            raw = timed[a[-1]][0]
            if raw[-1:] in ".،؟!?:;۔":
                continue
            b.insert(0, a.pop())
        # a word-count cut must not strand a function word at the end of a chunk ("...transformed my"):
        # articles, prepositions, possessives and conjunctions belong with the phrase that follows them.
        # One move per boundary is not enough: a cut can land on two of them ("...my sleep in a"), and
        # moving only the last one still leaves the caption reading "...my sleep in". Keep moving until the
        # chunk ends on a word that can carry it, and when the next chunk is already full, pull its first
        # word back instead, so the bound pair stays together on one side of the break.
        for k in range(len(merged) - 1):
            a, b = merged[k], merged[k + 1]
            # 1. hand trailing function words forward while the next chunk has room
            while len(a) >= 3 and len(b) < max_words:
                raw = timed[a[-1]][0]
                if _bare(raw) not in fw or raw[-1:] in ".,،؟!?:;":
                    break
                b.insert(0, a.pop())
            # 2. still stranded because the next chunk is full: keep the bound pair on this side and pull
            #    words forward until this chunk can carry its own break. b shrinks each step, so it ends.
            while len(a) >= 3 and len(b) > 1:
                raw = timed[a[-1]][0]
                if _bare(raw) not in fw or raw[-1:] in ".,،؟!?:;":
                    break
                a.append(b.pop(0))
        merged = self._split_to_fit(merged, timed)
        self._ck, self._cv = key, merged
        return merged

    def _caption_box(self):
        """The caption's type size at full size, the width it may use, and the lines it may take."""
        size0 = int(min(self.H * 0.052, self.W * 0.058))
        return size0, self.W * 0.84, (3 if self.H > self.W else 2)

    def _caption_fits(self, words):
        """Whether these words fit the caption box after the renderer's own shrink, without the last
        fallback that shows only the lines around the spoken word."""
        size0, max_w, max_lines = self._caption_box()
        f = font(size0, "bold")
        lines = self._caption_lines(words, f, max_w, max_lines)
        while len(lines) > max_lines and f.size > int(size0 * 0.62):
            f = font(f.size - 2, "bold")
            lines = self._caption_lines(words, f, max_w, max_lines)
        return len(lines) <= max_lines

    def _split_to_fit(self, chunks, timed):
        """Break any caption that is too big for the box into captions that fit.

        The renderer's last resort is to show only the lines around the spoken word, which makes the pill
        drop words the viewer has already read and jump as the window follows the voice. Splitting at a word
        boundary keeps every word on screen for the whole caption and keeps the run in order. Each piece takes
        as many words as still fit, so a long-word run yields full captions rather than one word per caption.
        """
        out = []
        for c in chunks:
            rest = list(c)
            while rest:
                words = [timed[i][0] for i in rest]
                if self._caption_fits(words):
                    out.append(rest)
                    break
                lo, hi, best = 1, len(rest) - 1, 0
                while lo <= hi:
                    mid = (lo + hi) // 2
                    if self._caption_fits([timed[i][0] for i in rest[:mid]]):
                        best, lo = mid, mid + 1
                    else:
                        hi = mid - 1
                # a single word too wide for the box cannot be helped by splitting; the renderer's shrink
                # is the only thing that can carry it, so hand it over as it is
                cut = best or 1
                if best and len(rest) - best == 1 and best >= 3:
                    # taking the most that fits would leave one word on its own, which is the stub this file
                    # already avoids; an even break fits by construction and reads as two captions
                    cut = (len(rest) + 1) // 2
                out.append(rest[:cut])
                rest = rest[cut:]
        return out

    def _captions(self, img, timed, t, accent, text_alpha=1.0):
        """timed: list of (word, start, end) in scene time. Shows one caption chunk at a time."""
        W, H = self.W, self.H
        cur = 0
        for i, (_, s, e) in enumerate(timed):
            if t >= s:
                cur = i
        if t < timed[0][1] - 0.05:
            return img
        chunks = self._caption_chunks(timed, 5 if H > W else 7)
        base_i = 0
        for c in chunks:
            if cur in c:
                base_i = c[0]
                chunk = timed[c[0]:c[-1] + 1]
                break
        else:
            chunk = timed[:1]
        size0 = int(min(H * 0.052, W * 0.058))
        f = font(size0, "bold")
        words = [w for w, _, _ in chunk]
        max_w = W * 0.84
        # the layout reserves room for this many lines above the caption's bottom edge; a chunk of
        # very long words that wraps further would grow the pill up into the bars
        max_lines = 3 if H > W else 2
        lines = self._caption_lines(words, f, max_w, max_lines)
        while len(lines) > max_lines and f.size > int(size0 * 0.62):
            f = font(f.size - 2, "bold")
            lines = self._caption_lines(words, f, max_w, max_lines)
        if len(lines) > max_lines:
            # still too tall: show the lines around the word being spoken, not the whole chunk
            first, n_seen = 0, 0
            for li, ln in enumerate(lines):
                if n_seen + len(ln) > cur - base_i:
                    first = li
                    break
                n_seen += len(ln)
            first = min(first, len(lines) - max_lines)
            skipped = sum(len(ln) for ln in lines[:first])
            lines = lines[first:first + max_lines]
            base_i += skipped
        lh = int(f.size * 1.35)
        box_h = lh * len(lines) + 24
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        top = int(H * 0.86) - box_h
        widest = max(sum(self._wl(f, x) for x in ln) + f.getlength(" ") * (len(ln) - 1) for ln in lines)
        d.rounded_rectangle(((W - widest) / 2 - 26, top, (W + widest) / 2 + 26, top + box_h), 20, fill=(0, 0, 0, 150))
        k = 0
        for li, ln in enumerate(lines):
            lw = sum(self._wl(f, x) for x in ln) + f.getlength(" ") * (len(ln) - 1)
            x = (W + lw) / 2 if self.rtl else (W - lw) / 2
            yy = top + 12 + li * lh
            for w in ln:
                ws = shape(w)
                fw = font(f.size, "bold", w)
                wl = fw.getlength(ws)
                active = (base_i + k) == cur
                a255 = int(255 * text_alpha)
                col = accent + (a255,) if active else (255, 255, 255, a255)
                if self.rtl:
                    x -= wl
                    draw_text(d, (x, yy), ws, fw, col)
                    x -= f.getlength(" ")
                else:
                    draw_text(d, (x, yy), ws, fw, col)
                    x += wl + f.getlength(" ")
                k += 1
        return Image.alpha_composite(img, lay)


def spectrum_bars(samples, t, n=28, win=0.06):
    """Audio-reactive levels 0..1 for time t (seconds into the narration)."""
    if samples is None or t < 0:
        return np.zeros(n)
    i = int(t * sfx.SR)
    seg = samples[max(0, i - int(win * sfx.SR)): i + int(win * sfx.SR)]
    if len(seg) < 64:
        return np.zeros(n)
    mag = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    freqs = np.fft.rfftfreq(len(seg), 1 / sfx.SR)
    edges = np.geomspace(90, 5000, n + 1)
    out = np.array([mag[(freqs >= a) & (freqs < b)].mean() if ((freqs >= a) & (freqs < b)).any() else 0 for a, b in zip(edges[:-1], edges[1:])])
    if out.max() <= 0:
        return np.zeros(n)
    shape_ = (out / out.max()) ** 0.6
    level = float(np.clip(np.sqrt((seg ** 2).mean()) * 9, 0, 1))
    return np.clip(0.12 + shape_ * level, 0, 1) * (level > 0.02)


def word_timing_audio(text, start, samples, sr=None, thresh=0.015, frame=0.02):
    """Place words on the speech envelope: boundaries follow cumulative *voiced* time, so pauses
    (commas, sentence ends) fall between words instead of stretching them. Falls back to length weighting."""
    sr = sr or sfx.SR
    words = text.split()
    if not words:
        return []
    n = int(frame * sr)
    k = len(samples) // n
    dur = len(samples) / sr
    if k < 4:
        return word_timing(text, start, start + dur)
    rms = np.sqrt((samples[: k * n].reshape(k, n) ** 2).mean(axis=1))
    voiced = (rms > thresh).astype(float)
    if voiced.sum() < len(words):
        return word_timing(text, start, start + dur)
    cum = np.concatenate([[0], np.cumsum(voiced)]) * frame
    total = cum[-1]
    wts = np.array([len(w) + 2 for w in words], float)
    edges = np.concatenate([[0], np.cumsum(wts)]) / wts.sum() * total
    t_end = lambda v: float(np.searchsorted(cum, v, side="left")) * frame
    t_start = lambda v: max(0.0, float(np.searchsorted(cum, v, side="right") - 1)) * frame
    out = []
    for i, w in enumerate(words):
        a, b = t_start(edges[i]), t_end(edges[i + 1])
        out.append((w, start + a, start + max(b, a + 0.05)))
    # words are contiguous in voiced time; stretch each word's end to the next start so the highlight never drops
    return [(w, a, (out[i + 1][1] if i + 1 < len(out) else e)) for i, (w, a, e) in enumerate(out)]


def word_timing(text, start, end):
    words = text.split()
    if not words:
        return []
    wts = [len(w) + 2 for w in words]
    tot = sum(wts)
    out, t = [], start
    for w, wt in zip(words, wts):
        d = (end - start) * wt / tot
        out.append((w, t, t + d)); t += d
    return out


def blend(a, b, p, kind):
    """Mix two frames. `p` is the mix itself (0 = a, 1 = b); the caller eases it, because the curve that is
    right for a background dissolve is not the curve that is right for a title arriving."""
    W, H = a.size
    if kind == "slide":
        out = Image.new("RGB", (W, H))
        off = int(W * p)
        out.paste(a, (-off, 0)); out.paste(b, (W - off, 0))
        return out
    if kind == "wipe":
        out = a.copy()
        out.paste(b.crop((0, 0, int(W * p), H)), (0, 0))
        return out
    if kind == "zoom":
        s = 1 + 0.25 * p
        az = a.resize((int(W * s), int(H * s)))
        l, tp = (az.width - W) // 2, (az.height - H) // 2
        return Image.blend(az.crop((l, tp, l + W, tp + H)), b, p)
    return Image.blend(a, b, p)


def read_wav(path):
    with wave.open(path) as w:
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def build_audio(project, durations, out_wav, music=None):
    total = sum(durations) + 1.0
    track = np.zeros(int(total * sfx.SR) + 10, dtype=np.float32)
    t0 = 0.0
    wh, pp, ch = sfx.whoosh(), sfx.pop(), sfx.chime()
    mood = getattr(project, "music", "calm")
    if music is None:
        music = mood in sfx.MOODS
    if music:
        bed = sfx.music_bed(total, mood if mood in sfx.MOODS else "calm") * float(getattr(project, "music_volume", 1.0))
        duck = np.ones(len(bed), dtype=np.float32)
        t0d = 0.0
        for sc, d in zip(project.scenes, durations):
            a = int((t0d + LEAD) * sfx.SR); b = a + int(max(1.5, sc.duration) * sfx.SR)
            duck[a:b] = DUCK
            t0d += d
        k = np.ones(int(0.25 * sfx.SR)) / int(0.25 * sfx.SR)
        duck = np.convolve(duck, k, mode="same").astype(np.float32)
        n = min(len(track), len(bed))
        track[:n] += bed[:n] * duck[:n]
    for i, (sc, d) in enumerate(zip(project.scenes, durations)):
        if sc.audio_path and os.path.exists(sc.audio_path):
            sfx.mix_into(track, read_wav(sc.audio_path), t0 + LEAD, 1.0)
        if i > 0:
            sfx.mix_into(track, wh, t0 - 0.1, 0.55)
        for j in range(min(3, len(sc.bullets))):
            sfx.mix_into(track, pp, t0 + 0.7 + j * 0.35, 0.35)
        t0 += d
    sfx.mix_into(track, ch, max(0, t0 - 0.9), 0.6)
    peak = np.abs(track).max()
    if peak > 0.98:
        track /= peak / 0.98
    pcm = (track * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sfx.SR); w.writeframes(pcm.tobytes())


_G = {}


def _init_worker(project_dict, fps, total_s):
    from ..core.project import Project, Scene
    d = dict(project_dict)
    scenes = [Scene(**x) for x in d.pop("scenes")]
    proj = Project(scenes=scenes, **d)
    W, H = ASPECTS.get(proj.aspect, ASPECTS["16:9"])
    durs = [scene_len(sc) for sc in proj.scenes]
    starts, acc = [], 0.0
    for dd in durs:
        starts.append(acc); acc += dd
    _r = SceneRenderer(W, H, proj.lang); _r.logo_path = proj.logo_path
    _audio = [read_wav(sc.audio_path) if sc.audio_path and os.path.exists(sc.audio_path) else None for sc in proj.scenes]
    # every scene's narration laid on one timeline: the audio bars follow what is sounding at this frame,
    # not which scene happens to be drawn, so a voice that runs past a cut keeps its bars on both sides
    voice = np.zeros(int((acc + 1.0) * sfx.SR) + 10, dtype=np.float32)
    for _i, _a in enumerate(_audio):
        if _a is not None:
            _s = int((starts[_i] + LEAD) * sfx.SR)
            _n = min(len(_a), len(voice) - _s)
            if _n > 0:
                voice[_s:_s + _n] += _a[:_n]
    _G.update(proj=proj, r=_r, durs=durs, starts=starts, acc=acc, fps=fps, total_s=total_s,
              audio=_audio, voice=voice)
    _G["timings"] = [word_timing_audio(sc.narration, LEAD, a) if a is not None else word_timing(sc.narration, LEAD, LEAD + max(1.5, sc.duration))
                     for sc, a in zip(proj.scenes, _G["audio"])]


def _handover(p, cut=0.5):
    """True until the handover, False at and after it: whose words are on screen.

    Fading the words instead cannot work while the two scenes are blended as whole frames: a fade multiplies
    the blend's own dilution, so a "half opacity" word is really at a quarter and sits there for several
    frames over a background that is still changing, which reads as a rendering fault. The words are drawn
    at full strength over the mixed backgrounds and cut at the midpoint, where the background is still
    moving, so the cut is invisible."""
    return p < cut


def _frame_bytes(fi):
    g = _G; r, proj, durs, starts = g["r"], g["proj"], g["durs"], g["starts"]
    t = fi / g["fps"]
    i = max(k for k, s_ in enumerate(starts) if s_ <= t) if t < g["acc"] else len(starts) - 1
    sc, ts, d = proj.scenes[i], t - starts[i], durs[i]
    prog = t / g["total_s"]
    # the background crossfades, the words do not: with both scenes' text blended, two sentences sat in
    # the same place at half opacity for most of the transition, which reads as a glitch rather than an
    # edit. The outgoing words hold until the midpoint and are cut there, the incoming words appear at it.
    p = ts / TRANS if (i > 0 and ts < TRANS) else 1.0
    bars = spectrum_bars(g["voice"], t - LEAD)
    if i > 0 and ts < TRANS and sc.transition != "slide":
        # the backgrounds crossfade on their own, then one scene's words are drawn on the result at full
        # strength: the outgoing scene's until the midpoint, the incoming scene's after it
        prev_sc = proj.scenes[i - 1]
        bg = blend(r.frame(prev_sc, durs[i - 1], durs[i - 1], i - 1, None, None, prog, bg_only=True),
                   r.frame(sc, min(ts, d), d, i, None, None, prog, bg_only=True),
                   mix_ease(p), sc.transition)
        if _handover(p):
            # the bars come from the narration on the shared timeline, so they are drawn on both sides of
            # the cut: with only the incoming half drawing them, a voice still sounding lost its bars for
            # the first half of the blend
            img = r.frame(prev_sc, durs[i - 1], durs[i - 1], i - 1, None, bars, prog, base=bg)
        else:
            img = r.frame(sc, min(ts, d), d, i, g["timings"][i], bars, prog, base=bg)
        return img.tobytes()
    # a slide never draws the outgoing frame, so its words cannot double: both stay at full strength and
    # travel with their frame
    img = r.frame(sc, min(ts, d), d, i, g["timings"][i], bars, prog)
    if i > 0 and ts < TRANS:
        prev = r.frame(proj.scenes[i - 1], durs[i - 1], durs[i - 1], i - 1, None, None, prog)
        img = blend(prev, img, mix_ease(p), sc.transition)
    return img.tobytes()


def render_video(project, out_path, progress=None, fps=FPS, workers=None):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found on PATH")
    from dataclasses import asdict
    W, H = ASPECTS.get(project.aspect, ASPECTS["16:9"])
    durs = [scene_len(sc) for sc in project.scenes]
    wav = out_path + ".audio.wav"
    build_audio(project, durs, wav)
    total_s = sum(durs) + 1.0
    n_frames = int(total_s * fps)
    workers = workers or max(1, min(8, (os.cpu_count() or 1) - 1 if (os.cpu_count() or 1) > 2 else 1))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", os.environ.get("GEXO_X264_PRESET", "veryfast"), "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    pd = asdict(project)
    pool = None
    try:
        if workers > 1:
            import multiprocessing as mp
            pool = mp.get_context("spawn").Pool(workers, _init_worker, (pd, fps, total_s))
            it = pool.imap(_frame_bytes, range(n_frames), chunksize=4)
        else:
            _init_worker(pd, fps, total_s)
            it = map(_frame_bytes, range(n_frames))
        for fi, b in enumerate(it):
            p.stdin.write(b)
            if progress and fi % fps == 0:
                progress(fi / n_frames)
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    finally:
        if pool:
            pool.terminate()
        if p.poll() is None:
            p.kill()
        # The wav is a temp built beside the deliverable. If it will not delete - another program holds it
        # on Windows, or the folder is read-only - that must not replace a render that already succeeded.
        try:
            if os.path.exists(wav):
                os.remove(wav)
        except OSError:
            pass
    return out_path
