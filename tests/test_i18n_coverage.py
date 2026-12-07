"""Every user-visible string the app can show must be mentioned by some test.

A list built once is a snapshot; this is the guard. Two states found this way had real defects - the row
that reports a damaged project file, and the dialog that hands over a path when nothing can open the file -
and both had been in the app for as long as the feature had.

The check reads the strings the app can actually reach (the keys passed to L() in gexocreator/ui/app.py,
including the ones built by concatenation) and compares each English string against the text of every file
under tests/. A key whose text appears nowhere is either a state nobody has ever looked at, or a deliberate
exception listed below with its reason.

The comparison is exact equality, not a subset: when a string on the allowlist does get covered, this fails
too, and the fix is to delete the entry. An allowlist nobody prunes becomes a place states go to be
forgotten.
"""
import ast
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# key -> why it is allowed to have no test that mentions it
ALLOWED = {
    # a choice label inside a dropdown or a list of switches: the control is on a screen the suite walks,
    # the label is one of several and asserting each one would restate the widget tree
    "hook_first": "an option label on the new-project screen; the screen is walked, the label is not asserted",
    "image": "an optional field label on the edit screen; the field is walked, the label is not asserted",
    "logo": "an optional field label on the settings screen; the field is walked, the label is not asserted",
    "music_off": "a music choice label; the dropdown is walked, the label is not asserted",
    "music_upbeat": "a music choice label; the dropdown is walked, the label is not asserted",
    "tone_energetic": "a tone choice label; the dropdown is walked, the label is not asserted",
    "tone_friendly": "a tone choice label; the dropdown is walked, the label is not asserted",
    "tone_serious": "a tone choice label; the dropdown is walked, the label is not asserted",
    "trans_fade": "a transition choice label; the dropdown is walked, the label is not asserted",
    "trans_slide": "a transition choice label; the dropdown is walked, the label is not asserted",
    "trans_wipe": "a transition choice label; the dropdown is walked, the label is not asserted",
    "trans_zoom": "a transition choice label; the dropdown is walked, the label is not asserted",
    "vol_low": "a volume choice label; the dropdown is walked, the label is not asserted",
    "vol_loud": "a volume choice label; the dropdown is walked, the label is not asserted",
    # a state that needs something the browser suite does not have: a render host, or a live model call
    "interrupted": "only after a render host restarts mid-job; the suite runs with no host",
    "queued": "only once a job is queued on a render host; the suite runs with no host",
    "step_script": "the progress line while a script is being written; needs a live model call, which the suite never makes",
    "variant_done": "the confirmation after an extra aspect ratio is rendered; needs a render host",
    "manual_only": "a platform row that can only be posted by hand; no browser test seeds that registry state",
    "reminded": "the line after a reminder is exported by hand; the reminder path is unit-tested, this line is not asserted",
    "resume_hint": "shown when a project stopped before its video; no browser test seeds a half-finished project",
    "demo": "the banner for an install with no API key; reachable, but no test asserts it",
    # sentences beside a control that is itself asserted
    "broken_hint": "the hint beside an unreadable project; the row and its delete button are asserted, the sentence is not",
    "open_failed_help": "the help line in the could-not-open dialog; the dialog, its path and its buttons are asserted, the sentence is not",
    "link_help": "the line under the credential fields; the form is asserted, the sentence is not",
    "last_scene": "the refusal when the last scene is deleted; the delete path is unit-tested, the message is not asserted",
    "scene_added": "the confirmation after adding a scene; the scene editor is walked, this message is not asserted",
}


def _strings():
    src = open(os.path.join(ROOT, "gexocreator", "core", "i18n.py"), encoding="utf-8").read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "STRINGS":
            return ast.literal_eval(node.value)["en"]
    raise AssertionError("STRINGS not found in gexocreator/core/i18n.py")


def _used_keys(en):
    app = open(os.path.join(ROOT, "gexocreator", "ui", "app.py"), encoding="utf-8").read()
    used = set(re.findall(r'\bL\("([a-z0-9_]+)"\)', app))
    for prefix in re.findall(r'L\("([a-z0-9_]+_)"\s*\+', app):
        used |= {k for k in en if k.startswith(prefix)}
    return used


def _plain(text):
    """One spelling for comparison: adjacent string literals joined, and any run of whitespace as one space.

    Without this a sentence wrapped across two literals in a test - which is how a long sentence is written -
    never matches, and the check would report a covered string as uncovered.
    """
    joined = re.sub(r"""(['"])\s*\1""", "", text)      # a literal split across lines, single or double quoted
    return re.sub(r"\s+", " ", joined)


def _test_text():
    out = []
    for path in glob.glob(os.path.join(ROOT, "tests", "**", "*.py"), recursive=True):
        out.append(open(path, encoding="utf-8").read())
    return "\n".join(out)


def uncovered():
    en = _strings()
    text = _test_text()
    missing = {}
    for key in sorted(_used_keys(en)):
        value = en.get(key)
        assert value is not None, f"the app asks for {key!r}, which is not in the English strings"
        probe = value.split("{")[0].strip() if "{" in value else value
        if probe and _plain(probe) not in _plain(text):
            missing[key] = value
    return missing


def test_every_user_visible_string_is_mentioned_by_a_test():
    missing = uncovered()
    new = {k: v for k, v in missing.items() if k not in ALLOWED}
    assert not new, (
        "these strings are shown to the user and no test mentions them - render the state and assert it, or "
        "add the key to ALLOWED with the reason it is not worth one:\n"
        + "\n".join(f"  {k}: {v}" for k, v in new.items()))
    pruned = sorted(set(ALLOWED) - set(missing))
    assert not pruned, (
        "these keys are on the allowlist but are now covered by a test, so the entry is stale and should be "
        f"deleted: {pruned}")
