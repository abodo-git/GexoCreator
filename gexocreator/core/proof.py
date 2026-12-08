"""Language checks that need no dictionary.

The class this exists for was measured on a real run: the writer put "الميالتونين" in the narration and
"الميلاتونين" in the bullet of the same scene, so one video showed the same word spelled two ways, and both
went to the voice and the burned captions. A spell checker needs a dictionary the app does not ship; two
spellings of one word inside one scene needs only the words already there.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[\u0621-\u064A]+")
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_FIGURE = re.compile(r"\d+(?:[.,]\d+)?\s*[%٪]?")


def words(text: str) -> list:
    return _WORD.findall(text or "")


def _distance_one(a: str, b: str) -> bool:
    """True when one insertion, deletion, substitution or adjacent swap turns a into b.

    The swap matters: the pair this was written for, "الميلاتونين" and "الميالتونين", is two adjacent letters
    exchanged, which plain Levenshtein counts as two edits and would have missed the defect it exists for."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) != len(b):
        if len(a) > len(b):
            a, b = b, a
        i = j = 0
        slack = 1
        while i < len(a) and j < len(b):
            if a[i] == b[j]:
                i += 1
                j += 1
                continue
            if not slack:
                return False
            slack = 0
            j += 1
        return True
    diff = [k for k in range(len(a)) if a[k] != b[k]]
    if len(diff) == 1:
        return True
    if len(diff) == 2 and diff[1] == diff[0] + 1:
        k = diff[0]
        return a[k] == b[k + 1] and a[k + 1] == b[k]
    return False


def _shares_opening(a: str, b: str, n: int) -> bool:
    return a[:n] == b[:n]


def same_word_two_ways(text: str, min_len: int = 4, min_prefix: int = 4) -> list:
    """Pairs of different words in this text that are one letter apart and neither a piece of the other.

    Two guards keep ordinary Arabic out of the report, and both were measured on the first real run rather
    than imagined. The substring guard drops "الليل"/"الليلة": one letter apart but one contains the other,
    which is grammar. The opening guard drops "بساعة"/"بسرعة" and "ليلا"/"ليلة", which that same run produced
    as ordinary words one letter apart: a misspelling of one word keeps the word's opening, and these do not
    share four letters with the other spelling. "الميالتونين" and "الميلاتونين" share "المي", so they stay."""
    seen, pairs = [], []
    for w in words(text):
        if len(w) < min_len or w in seen:
            continue
        for other in seen:
            if (_distance_one(w, other) and w not in other and other not in w
                    and _shares_opening(w, other, min_prefix)):
                pairs.append((other, w))
        seen.append(w)
    return pairs


def numbers(text: str) -> list:
    """Every figure in this text, in order, with its percent sign and in one spelling: Arabic-Indic digits read
    as the same figure as Latin ones, so "٧٠٪" and "70%" are the same number and a change of base is not a
    change of figure."""
    return [n.replace("٪", "%").replace(" ", "") for n in _FIGURE.findall((text or "").translate(_DIGITS))]


def numbers_kept(draft: str, draft_bullets, fixed: str, fixed_bullets) -> bool:
    """True when the corrected scene carries the same figures as the draft, in the same order.

    The proofread edits text that is spoken and burned into the captions: a model that fixes "تهيئه" can also
    "fix" a 70% into a 60% or a duration into another duration, and nothing downstream would catch it - the
    voice reads it, the caption shows it, the video ships. So the figures have to come back unchanged."""
    a = numbers(draft) + [n for b in (draft_bullets or []) for n in numbers(str(b))]
    b = numbers(fixed) + [n for b in (fixed_bullets or []) for n in numbers(str(b))]
    return a == b
