"""Every warning kind the app can produce has a sentence of its own, in both languages.

The pack says things in English inside spec.json, and the screen says them in the user's language through
WARN_KEYS in ui/app.py. A kind missing from that map does not vanish - it falls back to t(lang, "warn_unknown"),
so the user is told a warning happened and never which part of their work is wrong. That is what happened to
the missing cover on 2026-12-15: spec.json named the cover, and the screen said only that something was
unrecognised.

Parent, 2026-12-15 06:09: "كل نوع تحذير في spec.json يجب أن يكون له سطر على الشاشة بالعربية، لا الغطاء وحده.
أضف حارسًا يعدّ الأنواع ويقارنها بالجمل، فيسقط حين يظهر نوع بلا جملة."

This is that guard. It reads the kinds out of the source rather than a list kept by hand, so a new kind added
tomorrow fails here until it has words.
"""
import glob
import os
import re

from gexocreator.core.i18n import STRINGS, t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def kinds_in_the_code():
    kinds = set()
    for f in glob.glob(os.path.join(ROOT, "gexocreator", "publish", "*.py")):
        src = open(f, encoding="utf-8").read()
        kinds |= set(re.findall(r'"kind":\s*"([a-z_]+)"', src))
    return kinds


def warn_keys():
    from gexocreator.ui.app import WARN_KEYS
    return WARN_KEYS


def test_every_kind_the_code_can_emit_is_in_the_sentence_map():
    kinds = kinds_in_the_code()
    assert kinds, "the scan found no kinds at all - the guard is not looking at the code"
    missing = sorted(k for k in kinds if k not in warn_keys())
    assert not missing, f"these warning kinds reach the screen with no sentence of their own: {missing}"


def test_every_sentence_exists_in_both_languages_and_is_not_the_fallback():
    keys = sorted(set(warn_keys().values()))
    assert keys
    for key in keys:
        assert key != "warn_unknown", "a kind is mapped to the fallback: that is a kind with no sentence"
        for lang in ("en", "ar"):
            assert key in STRINGS.get(lang, {}), f"{key} has no {lang} sentence"
            text = t(lang, key)
            assert text and text != key, (lang, key, text)


def test_each_sentence_formats_on_the_fields_its_kind_carries():
    """A sentence with a {placeholder} its check does not carry raises inside the click handler, which is how
    the length wording once broke a post with no length fields."""
    from gexocreator.ui.app import warning_sentence
    fields = {
        "video": {"missing": True, "path": "/x/v.mp4"},
        "cover": {"missing": True, "path": "/x/v.cover.png"},
        "aspect": {"aspect": "16:9", "ok": "9:16"},
        "length": {"seconds": 200, "max": 140},
        "tags": {"limit": 280, "dropped": 3},
        "caption": {"limit": 280, "lost": 12},
        "length_unknown": {"path": "/x/v.mp4"},
        "reminder": {"path": "/x/reminder.ics", "reason": "Permission denied"},
        "verify_unrecorded": {"reason": "Read-only file system"},
        "link_unrecorded": {"reason": "Read-only file system"},
        "post_uncertain": {"reason": "the post went out, then reading the response failed"},
    }
    kinds = kinds_in_the_code()
    assert set(fields) == kinds, f"this test carries fields for {sorted(fields)}, the code emits {sorted(kinds)}"
    for kind, extra in fields.items():
        for lang in ("en", "ar"):
            said = warning_sentence(dict(extra, kind=kind), lang, "TikTok")
            assert said and "{" not in said, (kind, lang, said)
