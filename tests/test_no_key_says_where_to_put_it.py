"""A person with no key is told what is missing and where to put it, not shown a stack trace.

Measured 2026-12-17, driving the app the way a person meets it: `python -m gexocreator "test idea" --lang en`
on an install with no key ended in a Python traceback whose last line was
`gexocreator.core.pipeline.MissingKey: missing API key`. The sentence that belongs there already exists in
gexocreator/core/errors.py - "No Gemini API key yet. Add one in Settings, or turn on Demo mode to try the app
without one." - and the UI already uses it. The command line never did.

So: the command exits non-zero, prints that sentence in the language asked for, and prints no traceback.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EN = "No Gemini API key yet. Add one in Settings, or turn on Demo mode to try the app without one."
AR = "لا يوجد مفتاح Gemini بعد"


def run_cli(tmp_path, lang):
    home = tmp_path / f"home-{lang}"
    (home / "projects").mkdir(parents=True)
    (home / "settings.json").write_text(json.dumps({"ui_lang": lang, "text_model": "", "tts_model": ""}),
                                        encoding="utf-8")
    env = dict(os.environ, GEXO_HOME=str(home), PYTHONPATH=ROOT, GEXO_NO_TICKER="1")
    env.pop("GEXO_GEMINI_KEY", None)
    return subprocess.run([sys.executable, "-m", "gexocreator", "a topic with no key", "--lang", lang,
                           "--out", str(tmp_path / f"out-{lang}")],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def test_a_missing_key_is_a_sentence_in_english(tmp_path):
    done = run_cli(tmp_path, "en")
    out = f"{done.stdout}\n{done.stderr}"
    assert done.returncode != 0, f"a run with no key reported success: {out[-500:]}"
    assert EN in out, f"the command never said what was missing or where to put it: {out[-700:]!r}"
    assert "Traceback (most recent call last)" not in out, (
        f"a person with no key got a stack trace instead of a sentence: {out[-700:]!r}")


def test_a_missing_key_is_a_sentence_in_arabic(tmp_path):
    done = run_cli(tmp_path, "ar")
    out = f"{done.stdout}\n{done.stderr}"
    assert done.returncode != 0, f"a run with no key reported success: {out[-500:]}"
    assert AR in out, f"the Arabic run never said what was missing: {out[-700:]!r}"
    assert "Traceback (most recent call last)" not in out, (
        f"a person with no key got a stack trace instead of a sentence: {out[-700:]!r}")
