"""Hook-first scripts. What can be proven offline is the plumbing: the prompt carries the rules, the
pipeline checks what comes back, retries once with the reason, and repairs instead of failing.
Whether Gemini obeys the rules is NOT proven here; that needs a live run with a key."""
import copy
import pytest

from gexocreator.core.gemini import MockBackend, build_script_prompt, HOOK_RULES
from gexocreator.core.pipeline import stage_script, hook_problems, HOOK_MAX_WORDS
from gexocreator.core.project import Project


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_prompt_carries_the_hook_rules_only_when_asked(lang):
    off = build_script_prompt("habits", lang, "calm", 3)
    on = build_script_prompt("habits", lang, "calm", 3, hook=True)
    assert "Hook rules" not in off and '"hook"' not in off, "the hook rules leaked into the normal prompt"
    assert HOOK_RULES in on and '"hook": str' in on and "at most 12 words" in on and "No greeting" in on
    for line in off.splitlines():
        assert line in on, f"the hook prompt lost a line of the normal prompt: {line[:60]!r}"
    assert "Arabic" in on if lang == "ar" else "English" in on
    assert "REJECTED-REASON" in build_script_prompt("x", "en", "calm", 3, True, "REJECTED-REASON")


@pytest.mark.parametrize("lang,idea", [("en", "habits"), ("ar", "العادات")])
def test_mock_script_opens_on_the_hook_and_the_field_matches(lang, idea):
    p = stage_script(Project(idea=idea, lang=lang, hook_first=True), MockBackend(), 3)
    assert p.hook and p.scenes[0].narration.startswith(p.hook), f"narration {p.scenes[0].narration[:60]!r} does not start with {p.hook!r}"
    assert len(p.hook.split()) <= HOOK_MAX_WORDS
    assert hook_problems(p.hook, p.scenes[0].narration) == []
    assert len(p.scenes[0].title.split()) <= 6


def test_without_hook_first_nothing_changes():
    a = stage_script(Project(idea="habits"), MockBackend(), 3)
    assert a.hook == ""
    assert not a.scenes[0].narration.startswith("Why does")


@pytest.mark.parametrize("hook,narr,expect", [
    ("Why do habits fail?", "Why do habits fail? Because...", []),
    ("", "x", ["no hook"]),
    ("Welcome to my channel about habits", "Welcome to my channel about habits and more", ["greeting"]),
    ("In this video we look at habits", "In this video we look at habits.", ["greeting"]),
    ("مرحبا بكم في قناتي", "مرحبا بكم في قناتي اليوم", ["greeting"]),
    (" ".join(["word"] * 20), " ".join(["word"] * 20) + " more", ["words"]),
    ("Why do habits fail?", "Habits fail for a reason.", ["does not start"]),
])
def test_hook_problems_names_each_reason(hook, narr, expect):
    probs = hook_problems(hook, narr)
    assert len(probs) == len(expect) and all(any(e in p for p in probs) for e in expect), f"{hook!r}: {probs}"


class _Scripted(MockBackend):
    """Returns the scripted replies in order and records every call, so a retry can be seen."""
    def __init__(self, *hooks):
        self.hooks, self.calls = list(hooks), []

    def script(self, idea, lang, tone, n_scenes=5, hook=False, note=""):
        self.calls.append(note)
        d = self._script(idea, lang, n_scenes)
        h = self.hooks.pop(0) if self.hooks else "Why does it matter?"
        d["hook"] = h
        d["scenes"][0]["narration"] = h + " More follows here."
        return d


def test_a_bad_hook_is_retried_once_with_the_reason_and_the_good_one_is_used():
    b = _Scripted("Welcome to this video about habits", "Why do habits fail so fast?")
    p = stage_script(Project(idea="habits", hook_first=True), b, 3)
    assert len(b.calls) == 2 and "greeting" in b.calls[1], f"calls: {b.calls}"
    assert p.hook == "Why do habits fail so fast?"


def test_a_hook_that_stays_bad_is_repaired_not_fatal():
    long = "Habits are one of the most interesting and widely discussed topics in the whole of modern self improvement science today"
    b = _Scripted(long, long)
    p = stage_script(Project(idea="habits", hook_first=True), b, 3)
    assert len(b.calls) == 2, "exactly one retry"
    assert 0 < len(p.hook.split()) <= HOOK_MAX_WORDS and p.scenes[0].narration.startswith(p.hook), (p.hook, p.scenes[0].narration[:60])


def test_a_good_first_hook_costs_no_retry():
    b = _Scripted("Why do habits fail?")
    stage_script(Project(idea="habits", hook_first=True), b, 3)
    assert len(b.calls) == 1


def test_old_project_files_load_without_the_hook_fields(tmp_path):
    import json
    path = str(tmp_path / "p.json")
    Project(title="x").save(path)
    d = json.load(open(path)); d.pop("hook_first"); d.pop("hook")
    json.dump(d, open(path, "w"))
    q = Project.load(path)
    assert (q.hook_first, q.hook) == (False, "")
