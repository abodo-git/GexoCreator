"""The copy lint, and the defect it was written for.

On 6 Dec one screen showed "مثال: ٣ نصائح" with an Arabic-Indic three directly above a dropdown reading
5 and a field reading 16:9. Two numeral systems on one screen, visible to any reader and invisible to
every test. These tests hold the rule and prove it can fail.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check_copy  # noqa: E402


def test_the_real_copy_has_no_arabic_indic_digits():
    assert check_copy.problems() == []


def test_the_arabic_indic_digit_is_reported_with_its_key_and_line(tmp_path):
    """The negative control: the string that was on screen must be caught, named, and located."""
    f = tmp_path / "i18n.py"
    f.write_text('STRINGS = {\n    "ar": {\n        "idea_hint": "سطر واحد يكفي، مثال: ٣ نصائح",\n    },\n'
                 '    "en": {"idea_hint": "One line is enough, e.g. 3 tips"},\n}\n', encoding="utf-8")
    found = check_copy.problems(str(f))
    assert len(found) == 1, found
    assert "ar.idea_hint" in found[0] and ":3:" in found[0], found[0]
    assert "٣" in found[0]


def test_western_digits_and_arabic_words_pass(tmp_path):
    f = tmp_path / "i18n.py"
    f.write_text('STRINGS = {\n    "ar": {"a": "3 نصائح", "b": "16:9", "c": "عدد المشاهد"},\n'
                 '    "en": {"a": "3 tips", "b": "16:9", "c": "Scenes"},\n}\n', encoding="utf-8")
    assert check_copy.problems(str(f)) == []


def test_a_key_in_one_locale_only_is_reported(tmp_path):
    """The defect a frame showed: the English progress line read "78% of_work" while the Arabic beside it
    read "78% من العمل". Nothing was wrong with either screen's layout; one locale had no string."""
    f = tmp_path / "i18n.py"
    f.write_text('STRINGS = {\n    "en": {"of_work": "of the work"},\n'
                 '    "ar": {"of_work": "من العمل", "idea_hint": "سطر واحد يكفي"},\n}\n', encoding="utf-8")
    found = check_copy.problems(str(f))
    assert len(found) == 1, found
    assert "ar.idea_hint" in found[0] and ":3:" in found[0], found[0]
    assert "en" in found[0]


def test_the_real_copy_has_every_key_in_both_locales():
    assert check_copy.missing_strings() == []
