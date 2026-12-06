#!/usr/bin/env python3
"""Real-voice check: what the timing, the caption highlight and the bars do on a real voice.

The synthetic stand-in has known word boundaries and a voice-shaped spectrum. A real TTS voice does not:
it pauses where the model felt like pausing, its loudness wanders, and `word_timing_audio` has to find the
word edges in audio it has never seen. This script runs that measurement path and prints numbers instead of
a verdict.

Two modes, and the second one spends money:

    python tools/live_voice_check.py --dry
        No network, no key. Runs the whole measurement path on the offline backend's synthetic audio, so
        the harness itself is proven before anyone pays for a real call.

    GEXO_KEY_FILE=/path/to/key python tools/live_voice_check.py
        One short script call and four short Arabic lines of real TTS. The key is read from the file and
        never printed; the wrapper (tools/live_voice_check.sh) deletes the file on the way out.

What it reports, per line: characters sent, audio seconds, speech rate, the share of the audio above the
voiced threshold, the word spans the highlight would use, and whether any span is empty, runs past the
audio, or overlaps the next. Then the bars' profile on real audio, and where the cut lands between two real
scenes. Nothing here decides that a voice sounds good; it measures the things the renderer assumes.
"""
from __future__ import annotations
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.project import Project, Scene                      # noqa: E402
from gexocreator.video import render, sfx                                # noqa: E402
from gexocreator.video.render import (spectrum_bars, word_timing_audio,  # noqa: E402
                                      scene_len, ASPECTS)

# Four short lines: one plain, one with a comma pause, one with a question, one with a numeral and a Latin
# word, because those are the three places a voice's timing and the caption's highlight disagree.
LINES = [
    "قلل الأدوات وانشر مبكرًا",
    "الفكرة بسيطة، لكن التنفيذ هو الفرق",
    "هل تعرف لماذا يهم هذا أكثر مما تتخيل؟",
    "استخدم 3 أدوات فقط مع Notion كل أسبوع",
]
VOICE = "Kore"
IDEA = "ثلاث نصائح للنوم العميق"


def _voiced_fraction(samples, sr, thresh=0.015, frame=0.02):
    n = int(frame * sr)
    k = len(samples) // n
    if k < 4:
        return 0.0
    rms = np.sqrt((samples[: k * n].reshape(k, n) ** 2).mean(axis=1))
    return float((rms > thresh).mean())


def _spans(text, samples, sr, dur):
    """The word spans the caption highlight would use, and what is wrong with them."""
    spans = word_timing_audio(text, 0.0, samples, sr)
    words = text.split()
    problems = []
    if len(spans) != len(words):
        problems.append(f"{len(spans)} spans for {len(words)} words")
    empty = [w for w, a, b in spans if b - a < 0.06]
    if empty:
        problems.append(f"spans under 60 ms: {empty}")
    if spans and spans[-1][2] > dur + 0.05:
        problems.append(f"last span ends at {spans[-1][2]:.2f}s, past the audio's {dur:.2f}s")
    drops = [f"{spans[i][0]}->{spans[i+1][0]}" for i in range(len(spans) - 1) if spans[i][2] < spans[i + 1][1] - 1e-6]
    if drops:
        problems.append(f"the highlight would drop between: {drops}")
    lens = [b - a for _, a, b in spans]
    ratio = (max(lens) / (sum(lens) / len(lens))) if lens else 0.0
    return spans, problems, ratio


def _bars_profile(samples, sr, dur):
    times = [dur * f for f in (0.2, 0.5, 0.8)]
    out = []
    for t in times:
        b = spectrum_bars(samples, t)
        out.append({"t": round(t, 2), "distinct": len({round(float(x), 1) for x in b}),
                    "spread": round(float(b.max() - np.sort(b)[len(b) // 2]), 2),
                    "peak": round(float(b.max()), 2)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default="", help="file holding the API key; read, never printed")
    ap.add_argument("--dry", action="store_true", help="offline backend, synthetic audio, no network")
    ap.add_argument("--out", default="", help="where to write the JSON report")
    a = ap.parse_args()
    if not a.dry and not a.key_file:
        ap.error("give --dry, or --key-file with the key in it")

    from gexocreator.core.gemini import GeminiBackend, MockBackend
    if a.dry:
        backend, mode = MockBackend(), "dry (synthetic audio, no network)"
    else:
        with open(a.key_file, encoding="utf-8") as f:
            backend = GeminiBackend(f.read().strip())
        mode = "live"

    report = {"mode": mode, "voice": VOICE, "lines": [], "bars": [], "cut": {}, "script": {}}
    print(f"mode: {mode}")

    # 1. one short script call: what the model's own wording does to a two-scene project
    try:
        d = backend.script(IDEA, "ar", "warm", n_scenes=2, hook=True)
        nars = [s.get("narration", "") for s in d.get("scenes", [])]
        report["script"] = {
            "title": d.get("title", ""),
            "hook": d.get("hook", ""),
            "narration_words": [len(n.split()) for n in nars],
            "narration": nars,
            "tts_model": getattr(backend, "tts_tag", "synthetic"),
        }
        report["script"]["usage"] = dict(getattr(backend, "last_usage", {}) or {})
        print(f"script: title {d.get('title','')!r}, hook {bool(d.get('hook'))}, "
              f"narration words {report['script']['narration_words']}")
        print(f"script usage: {json.dumps(report['script']['usage'], ensure_ascii=False)}")
    except Exception as e:                                        # a failed script call is a result too
        report["script"] = {"error": f"{type(e).__name__}: {e}"}
        print(f"script: FAILED {type(e).__name__}: {e}")

    # 2. four short lines through the real voice
    total_chars = 0
    for i, text in enumerate(LINES):
        wav = f"/tmp/live_voice_{i}.wav"
        chars = len(text)
        total_chars += chars
        try:
            dur = backend.tts(text, VOICE, wav)
        except Exception as e:
            report["lines"].append({"text": text, "chars": chars, "error": f"{type(e).__name__}: {e}"})
            print(f"line {i}: FAILED {type(e).__name__}: {e}")
            continue
        samples, sr = render.read_wav(wav), sfx.SR
        spans, problems, ratio = _spans(text, samples, sr, dur)
        vf = _voiced_fraction(samples, sr)
        row = {"text": text, "chars": chars, "seconds": round(dur, 2),
               "words": len(text.split()), "words_per_second": round(len(text.split()) / dur, 2),
               "voiced_fraction": round(vf, 2), "longest_span_over_mean": round(ratio, 2),
               "problems": problems,
               "spans": [(w, round(s, 2), round(e, 2)) for w, s, e in spans]}
        row["usage"] = dict(getattr(backend, "last_usage", {}) or {})
        report["lines"].append(row)
        print(f"line {i} usage: {json.dumps(row['usage'], ensure_ascii=False)}")
        report["bars"].append({"text": text, "profile": _bars_profile(samples, sr, dur)})
        print(f"line {i}: {chars:3d} chars, {dur:5.2f}s, {row['words_per_second']} words/s, "
              f"voiced {vf:.2f}, longest/mean span {ratio:.2f}"
              + ("" if not problems else "  PROBLEMS: " + "; ".join(problems)))

    # 3. two real lines into a 9:16 render: where does the cut land against the last word of scene 1?
    ok = [r for r in report["lines"] if "error" not in r]
    if len(ok) >= 2:
        scenes = []
        for i, row in enumerate(ok[:2]):
            sc = Scene(title=f"مشهد {i+1}", narration=row["text"], bullets=["نقطة"], style=i * 2)
            sc.audio_path = f"/tmp/live_voice_{LINES.index(row['text'])}.wav"
            sc.duration = row["seconds"]
            scenes.append(sc)
        p = Project(title=IDEA, lang="ar", aspect="9:16", scenes=scenes)
        cut = scene_len(scenes[0])
        last_word_end = ok[0]["spans"][-1][2] if ok[0]["spans"] else 0.0
        report["cut"] = {"scene_len": round(cut, 2), "last_word_of_scene_1_ends": round(last_word_end, 2),
                         "headroom_after_the_last_word": round(cut - last_word_end, 2)}
        print(f"cut: scene 1 is {cut:.2f}s, its last word ends at {last_word_end:.2f}s, "
              f"{cut - last_word_end:+.2f}s of room")

    usages = [r.get("usage", {}) for r in report["lines"] if r.get("usage")]
    audio_tokens = sum(u.get("candidatesTokenCount", 0) for u in usages)
    prompt_tokens = sum(u.get("promptTokenCount", 0) for u in usages)
    report["totals"] = {"tts_characters": total_chars, "tts_lines": len(LINES),
                        "script_calls": 1, "tts_calls": len(LINES),
                        "tts_prompt_tokens": prompt_tokens, "tts_audio_tokens": audio_tokens,
                        "voice_models": sorted({u.get("model", "") for u in usages if u.get("model")})}
    print(f"totals: {total_chars} characters over {len(LINES)} TTS lines, 1 script call, "
          f"{prompt_tokens} prompt + {audio_tokens} audio tokens")
    print(f"voice models that answered: {report['totals']['voice_models']}")
    print("charge: the API returns no price; multiply the counts above by the current published rate for "
          "the model named in the report")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"report written to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
