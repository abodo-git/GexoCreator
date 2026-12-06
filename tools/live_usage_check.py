#!/usr/bin/env python3
"""One short live call, to prove the cost meter reads something real.

The parent's finding: a live run happened and nobody could say what it cost, because the pipeline threw
away `usageMetadata`. This script makes one script call and one short TTS line and prints what the
responses themselves said about it: the model that answered and every field of its usageMetadata,
verbatim, plus the characters sent for the voice. It prints no price, because the API returns none.

    GEXO_KEY_FILE=/path/to/key python tools/live_usage_check.py
"""
from __future__ import annotations
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core.gemini import GeminiBackend        # noqa: E402

LINE = "قلل الأدوات وانشر مبكرًا"
IDEA = "ثلاث نصائح للنوم العميق"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", required=True)
    a = ap.parse_args()
    with open(a.key_file, encoding="utf-8") as f:
        backend = GeminiBackend(f.read().strip())

    out = {"script": {}, "tts": {}}
    print("text models this key has, in the order we try them:",
          ", ".join(backend._models()[0]))
    print("voice models this key has, in the order we try them:",
          ", ".join(backend._models()[1]))

    try:
        d = backend.script(IDEA, "ar", "warm", n_scenes=2)
        out["script"] = {"usage": backend.last_usage,
                         "scenes": len(d.get("scenes", [])), "title": d.get("title", "")}
        print("script: model", backend.last_usage.get("model"), "scenes", len(d.get("scenes", [])))
        print("script usageMetadata:", json.dumps(backend.last_usage, ensure_ascii=False))
    except Exception as e:                                   # a failed call is a result too
        out["script"] = {"error": f"{type(e).__name__}: {e}"}
        print("script: FAILED", type(e).__name__, e)

    try:
        dur = backend.tts(LINE, "Kore", "/tmp/usage_check.wav")
        out["tts"] = {"usage": backend.last_usage, "characters": len(LINE), "seconds": round(dur, 2)}
        print(f"tts: model {backend.last_usage.get('model')}, {len(LINE)} characters, {dur:.2f}s of audio")
        print("tts usageMetadata:", json.dumps(backend.last_usage, ensure_ascii=False))
    except Exception as e:
        out["tts"] = {"error": f"{type(e).__name__}: {e}"}
        print("tts: FAILED", type(e).__name__, e)

    print("price: the API returns none. The counts above are what it reported; the rate is the published one "
          "for the models named above.")
    with open("/tmp/usage_check.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
