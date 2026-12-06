#!/usr/bin/env python3
"""Lint the copy in gexocreator/core/i18n.py, per locale.

Two rules, both the kind no other gate can see:

* A locale must not mix numeral systems. The Arabic strings carried an Arabic-Indic three ("مثال: ٣ نصائح")
  while the dropdowns beside it showed Western 5 and 16:9, so one screen used two numeral systems.
* Every key must have a string in both locales. A key in one and not the other renders as the key itself:
  the English progress line said "Rendering video 35% · 78% of_work" while the Arabic beside it said
  "من العمل". It is mechanical, visible to a reader, and invisible to every test we had.

That second one is why this file exists as a lint and not as a test of one screen: the string is only
wrong in the locale nobody was looking at.

Adding a rule: put a function in RULES that takes (locale, key, value, line_no) and returns a problem
string or None.
"""
from __future__ import annotations

import re
import sys

I18N = "gexocreator/core/i18n.py"
ARABIC_INDIC = re.compile(r"[\u0660-\u0669\u06f0-\u06f9]")
STRING = re.compile(r'"([a-z_0-9]+)":\s*"((?:[^"\\]|\\.)*)"')


def no_arabic_indic_digits(locale: str, key: str, value: str, line_no: int):
    """Western digits everywhere: a technical Arabic UI reads "3 نصائح", not "٣ نصائح"."""
    m = ARABIC_INDIC.search(value)
    if m:
        return (f"{I18N}:{line_no}: {locale}.{key} uses the Arabic-Indic digit {m.group(0)!r} "
                f"({value[:60]!r}); use Western digits")
    return None


RULES = [no_arabic_indic_digits]


def missing_strings(path: str = I18N):
    """A key in one locale and not the other. Reported against the locale that does have it, with the line
    it is on, because the fix is to add the other one there."""
    by: dict[str, dict[str, int]] = {}
    for locale, key, value, line_no in strings(path):
        by.setdefault(locale, {})[key] = line_no
    out = []
    for here, there in (("en", "ar"), ("ar", "en")):
        for key in sorted(set(by.get(here, {})) - set(by.get(there, {}))):
            out.append(f"{I18N}:{by[here][key]}: {here}.{key} has no {there} string; "
                       f"it renders as the key itself")
    return out


def strings(path: str = I18N):
    """(locale, key, value, line_no) for every string, locale taken from the dict it sits in."""
    locale = ""
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            m = re.match(r'\s*"(en|ar)":\s*\{', line)
            if m:
                locale = m.group(1)
            for km in STRING.finditer(line):
                yield locale, km.group(1), km.group(2), line_no


def problems(path: str = I18N):
    out = list(missing_strings(path))
    for locale, key, value, line_no in strings(path):
        for rule in RULES:
            p = rule(locale, key, value, line_no)
            if p:
                out.append(p)
    return out


def main() -> int:
    found = problems()
    for p in found:
        print(p)
    if found:
        print(f"{len(found)} copy problem(s)")
        return 1
    print("copy ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
