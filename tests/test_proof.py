"""The language check that needs no dictionary.

The pair below is not invented: it is the scene from the first real end-to-end run, where the narration said
"الميالتونين" and the bullet beside it said "الميلاتونين", so the video showed one word spelled two ways and
both spellings went to the voice and the captions.
"""
from gexocreator.core.proof import same_word_two_ways


RECORDED = ("اترك هاتفك جانباً قبل النوم بساعة على الأقل. الضوء الأزرق يخدع عقلك ويمنع إفراز هرمون "
            "الميالتونين المهدئ. تحفيز هرمون الميلاتونين")


def test_the_recorded_defect_is_found():
    pairs = same_word_two_ways(RECORDED)
    assert ("الميالتونين", "الميلاتونين") in pairs or ("الميلاتونين", "الميالتونين") in pairs, pairs


def test_a_clean_scene_is_not_reported():
    clean = ("اجعل غرفة نومك مظلمة تماماً ومائلة للبرودة اللطيفة. هذا الانخفاض البسيط في حرارة جسمك "
             "يجعلك تغرق في نوم عميق بسرعة.")
    assert same_word_two_ways(clean) == []


def test_grammar_that_is_one_letter_apart_is_not_a_typo():
    """الليل and الليلة differ by one letter and one contains the other: that is Arabic, not a misspelling.
    A detector that reports it would cry wolf on every script."""
    assert same_word_two_ways("الليل طويل والليلة أطول، ثم الليل يعود") == []


def test_a_transposition_counts_as_one_edit():
    """الميالتونين and الميلاتونين exchange two adjacent letters, which plain Levenshtein calls two edits and
    would have missed the exact defect this exists for."""
    assert same_word_two_ways("هرمون الميالتونين ثم هرمون الميلاتونين")


def test_ordinary_words_one_letter_apart_are_not_reported():
    """On the first real run this check reported "بساعة"/"بسرعة" and "ليلا"/"ليلة": different words that happen
    to be one letter apart. A check that fires on those is a check people learn to ignore."""
    text = ("اترك هاتفك جانباً قبل النوم بساعة على الأقل. يجعلك تغرق في نوم عميق بسرعة. "
            "اختر عادة واحدة فقط وابدأ بها الليلة. نتمنى لك ليلا هادئة")
    assert same_word_two_ways(text) == []


def test_the_recorded_scene_reports_only_the_misspelling():
    """نفس مشهد التشغيل الحقيقي: الزوج المهم فقط، لا الأزواج السليمة التي حوله."""
    scene = ("الضوء الأزرق يخدع عقلك ويمنع إفراز هرمون الميالتونين المهدئ. "
             "تحفيز هرمون الميلاتونين يجعلك تنام بساعة أبكر وبسرعة أكبر الليلة، وليلا هادئة")
    assert same_word_two_ways(scene) == [("الميالتونين", "الميلاتونين")]


def test_the_figures_have_to_come_back_unchanged():
    """المراجعة تُصلح اللغة، لا الأرقام: نصٌّ يُقرأ ويُكتب في الكابشن، ورقمٌ تغيّر يمرّ إلى الفيديو."""
    from gexocreator.core.proof import numbers_kept

    draft = "سبعون بالمئة من الناس ينامون أقل من سبع ساعات، أي 70% منهم"
    assert numbers_kept(draft, [], draft + " كل ليلة", []) is True
    assert numbers_kept(draft, [], draft.replace("70%", "60%"), []) is False          # رقم تغيّر
    assert numbers_kept(draft, [], draft.replace(" أي 70% منهم", ""), []) is False     # رقم حُذف
    assert numbers_kept(draft, [], draft + " خلال 30 يوماً", []) is False              # رقم أُضيف
    assert numbers_kept("أولاً 5 ثم 10", [], "أولاً 10 ثم 5", []) is False             # ترتيب مختلف


def test_the_same_figure_in_arabic_digits_is_not_a_change():
    """٧٠٪ و70% رقم واحد: تغيير شكل الأرقام ليس تغييراً للرقم."""
    from gexocreator.core.proof import numbers_kept

    assert numbers_kept("نحو ٧٠٪ من البالغين", [], "نحو 70% من البالغين", []) is True


def test_a_figure_in_a_bullet_counts_too():
    from gexocreator.core.proof import numbers_kept

    assert numbers_kept("ساعة واحدة", ["7 ساعات"], "ساعة واحدة", ["8 ساعات"]) is False
    assert numbers_kept("ساعة واحدة", ["7 ساعات"], "ساعة واحدة", ["7 ساعات"]) is True
