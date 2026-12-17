"""A run says what it spent, in tokens and in money, and keeps the two apart.

Measured 2026-12-17: a live run wrote a project record with no usage in it at all. The backend holds the
API's own usageMetadata in `last_usage` and overwrites it on the next call, so the numbers that say what the
person's key was charged exist for a moment and are thrown away. Nothing in the app could answer "what did
that video cost me", which is the one question every run of a paid API raises.

Two rules the record has to keep:
  - what was measured (the model, the token counts the API reported) stays separate from what was computed
    (money), so nobody later reads an estimate as a bill;
  - a model with no published rate reports its tokens and says the price is unknown. It never guesses a
    rate and never breaks a run.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import pricing                    # noqa: E402
from gexocreator.core.pipeline import stage_script      # noqa: E402
from gexocreator.core.project import Project            # noqa: E402


class Stub:
    """A backend that answers a script and keeps what the API said it used, like the real one."""

    tts_tag = ""

    def __init__(self, model="gemini-3.8-flash", calls=None, scenes=2):
        self.last_usage = {"kind": "script", "model": model}
        self.usage_calls = calls if calls is not None else [
            {"kind": "script", "model": model, "promptTokenCount": 1000, "candidatesTokenCount": 500}]
        self._scenes = scenes

    def script(self, idea, lang, tone, n_scenes=5, hook=False, note=""):
        return {"title": "A title", "scenes": [{"narration": f"line {i}", "bullets": []}
                                               for i in range(self._scenes)]}


def test_the_record_carries_the_tokens_the_api_reported():
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub(), 2)
    assert getattr(p, "usage", []), "the record keeps no token counts at all"
    first = p.usage[0]
    assert first.get("model") == "gemini-3.8-flash", first
    assert first.get("tokens_in") == 1000 and first.get("tokens_out") == 500, first


def test_the_money_is_computed_and_kept_apart_from_the_tokens():
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub(), 2)
    cost = getattr(p, "cost", {})
    assert cost.get("total_usd", 0) > 0, f"no money was computed: {cost!r}"
    assert cost.get("read_on") == pricing.RATES_READ_ON and cost.get("source") == pricing.RATES_SOURCE, cost
    assert cost.get("complete") is True, cost
    for call in p.usage:
        assert not {"usd", "cost", "money"} & set(call), (
            f"a measured token row carries money in it: {call!r} - the two must stay separable")


def test_an_unpriced_model_reports_its_tokens_and_says_the_price_is_unknown():
    calls = [{"kind": "script", "model": "gemini-flash-latest",
              "promptTokenCount": 1000, "candidatesTokenCount": 500}]
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub(model="gemini-flash-latest", calls=calls), 2)   # must not raise
    cost = getattr(p, "cost", {})
    assert cost.get("unknown_models") == ["gemini-flash-latest"], cost
    assert cost.get("total_usd") == 0, cost
    assert cost.get("complete") is False, "a partial total must not be able to pass as the whole cost"
    assert p.usage and p.usage[0].get("tokens_in") == 1000, "the tokens were dropped along with the price"


def test_the_rate_that_applies_is_chosen_by_the_date():
    before = pricing.price([{"kind": "script", "model": "gemini-3.8-flash",
                             "tokens_in": 1_000_000, "tokens_out": 0}], on="2026-12-18")
    after = pricing.price([{"kind": "script", "model": "gemini-3.8-flash",
                            "tokens_in": 1_000_000, "tokens_out": 0}], on="2027-01-02")
    assert abs(before["total_usd"] - 0.75) < 1e-9, before
    assert abs(after["total_usd"] - 1.50) < 1e-9, after


def test_thinking_tokens_are_priced_as_output():
    """A live call on 2026-12-18 reported 407 in+out against a total of 1110; the difference is thinking,
    and the rate page bills thinking at the output rate. Pricing only the candidates understated it."""
    calls = [{"kind": "script", "model": "gemini-3.8-flash", "promptTokenCount": 103,
              "candidatesTokenCount": 304, "thoughtsTokenCount": 703, "totalTokenCount": 1110}]
    p = Project(idea="an idea", lang="en")
    stage_script(p, Stub(calls=calls), 2)
    assert p.usage[0]["tokens_out"] == 1007, p.usage[0]
    assert p.usage[0]["tokens_thinking"] == 703, p.usage[0]
    # 103/1M*0.75 + 1007/1M*3.75
    assert abs(p.cost["total_usd"] - 0.0038535) < 1e-6, p.cost   # rounded to a millionth of a dollar
