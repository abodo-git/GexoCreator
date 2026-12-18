"""A request the API refused for what it contained says what was refused, not "an error occurred".

Measured 2026-12-18 on a five-scene Arabic run: the voice call answered HTTP 400 "Input string cannot be
empty", the run stopped, and the card said "حدث خطأ" - an error occurred. classify() had no kind for a request
the API rejected on its content, so the app fell through to its last resort, which is the one sentence that
tells a person nothing and sends them to press Retry on the same thing again.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.errors import ERR, classify, friendly        # noqa: E402
from gexocreator.core.gemini import GeminiError                    # noqa: E402

BODY = ('HTTP 400: {"error": {"code": 400, "message": "Input string cannot be empty.", '
        '"status": "INVALID_ARGUMENT"}}')


def test_a_refused_request_is_its_own_kind():
    assert classify(GeminiError(BODY)) == "bad_request"


def test_the_card_says_the_request_was_refused_and_what_it_said():
    for lang in ("en", "ar"):
        said = friendly(GeminiError(BODY), lang)
        assert said and said != ERR[lang]["other"], f"the {lang} card fell back to the generic sentence"
        assert "empty" in said.lower() or "400" in said or "الطلب" in said, said
