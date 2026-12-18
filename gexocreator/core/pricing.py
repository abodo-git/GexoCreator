"""What a run cost, in money, computed from what the API said it used.

Rates were read from RATES_SOURCE on RATES_READ_ON and are kept as (effective date, input, output) per
1,000,000 tokens in USD on the paid tier. The date is not decoration: that page says the 3.8 and 3.6 Flash
models and both TTS models double on 2027-01-01, so a single undated number would quietly be wrong from the
first day of January. A rate is chosen by the date of the run, and the date it was read travels with every
figure this module produces.

Two names the app can call have no published rate on that page - `gemini-3.5-flash` and
`gemini-flash-latest`. For those the answer is the token counts and "price unknown for this model", never a
guessed rate and never a failed run.
"""
import datetime as dt

RATES_READ_ON = "2026-12-18"
RATES_SOURCE = "https://ai.google.dev/gemini-api/docs/pricing"

# model -> [(effective from, input $/1M, output $/1M)], oldest first. Paid tier, standard.
RATES = {
    "gemini-3.8-flash":          [("2000-01-01", 0.75, 3.75), ("2027-01-01", 1.50, 7.50)],
    "gemini-3.6-flash":          [("2000-01-01", 0.75, 3.75), ("2027-01-01", 1.50, 7.50)],
    "gemini-3.5-flash-lite":     [("2000-01-01", 0.30, 2.50)],
    "gemini-3.1-flash-lite":     [("2000-01-01", 0.25, 1.50)],
    "gemini-3.8-flash-tts":      [("2000-01-01", 0.50, 9.00), ("2027-01-01", 1.00, 18.00)],
    "gemini-3.8-flash-lite-tts": [("2000-01-01", 0.50, 6.00), ("2027-01-01", 1.00, 12.00)],
}


def rate_for(model: str, on: str = "") -> tuple:
    """(input, output) per 1M tokens for that model on that date, or () when there is no published rate."""
    rows = RATES.get(model)
    if not rows:
        return ()
    day = on or dt.date.today().isoformat()
    chosen = [r for r in rows if r[0] <= day]
    if not chosen:
        return ()
    _, tin, tout = chosen[-1]
    return (tin, tout)


def price(usage, on: str = "") -> dict:
    """The money for a list of measured calls, with the date and source it was computed from.

    Never raises on a model it does not know: that model's tokens are still counted in `tokens`, and its name
    goes into `unknown_models` so the record can say the price is unknown rather than zero by accident."""
    day = on or dt.date.today().isoformat()
    total = 0.0
    unknown = []
    for call in usage or []:
        model = call.get("model") or ""
        r = rate_for(model, day)
        if not r:
            if model and model not in unknown:
                unknown.append(model)
            continue
        total += (call.get("tokens_in") or 0) / 1_000_000 * r[0]
        total += (call.get("tokens_out") or 0) / 1_000_000 * r[1]
    return {"total_usd": round(total, 6), "unknown_models": unknown,
            # False means total_usd covers only the calls whose model had a published rate: a partial figure
            # must never be read as the whole cost (measured 2026-12-18: the ladder landed on
            # gemini-3.5-flash, which that page does not price at all).
            "complete": not unknown,
            "read_on": RATES_READ_ON, "source": RATES_SOURCE, "rates_from": day,
            "note": "computed from published rates, not a bill"}


def measured(calls) -> list:
    """The measured half: model and the token counts the API reported, and nothing computed.

    Thinking tokens are counted as output on purpose. The rate page says the output price includes them, and a
    live run on 2026-12-18 showed a script call reporting 407 in+out against a total of 1110 - the difference
    is thinking, and leaving it out would have priced the run at a third of what it cost."""
    out = []
    for c in calls or []:
        if not isinstance(c, dict):
            continue
        thoughts = c.get("thoughtsTokenCount", 0) or 0
        row = {"kind": c.get("kind", ""), "model": c.get("model", ""),
               "tokens_in": c.get("promptTokenCount", 0) or 0,
               "tokens_out": (c.get("candidatesTokenCount", 0) or 0) + thoughts,
               "tokens_thinking": thoughts,
               "tokens_total": c.get("totalTokenCount", 0) or 0}
        # Measured 2026-12-18, live: the backend kept the call's seconds and this rebuild dropped them, so the
        # project on disk had the model and the tokens and no time at all - the record looked fixed and still
        # could not say where a run's minute went. A row without a measurement does not get a made-up one.
        if "seconds" in c:
            row["seconds"] = c["seconds"]
        out.append(row)
    return out
