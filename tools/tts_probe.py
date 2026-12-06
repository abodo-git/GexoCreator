#!/usr/bin/env python3
"""Two questions, one bounded probe.

  1. models.list offers gemini-3.8-flash-tts, but a TTS call answered from 3.1. Does 3.8 answer at all,
     and if not, what does it say? The listing's supportedGenerationMethods names the endpoint it wants.
  2. The response billed 80 audio tokens for 2.70 s of audio: 29.6 per second against a published 25.
     Is the billed audio the audio before trim_silence? Print both durations and both ratios.

Costs at most two short TTS lines.
"""
from __future__ import annotations
import argparse, base64, json, os, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gexocreator.core import gemini                                   # noqa: E402
from gexocreator.core.gemini import decode_audio, write_wav, trim_silence   # noqa: E402

LINE = "قلل الأدوات وانشر مبكرًا"
VOICE = "Kore"
MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview"]


def listing(key):
    req = urllib.request.Request(gemini.MODELS_URL, headers={"x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read()).get("models", [])


def tts_once(key, model):
    body = {"contents": [{"parts": [{"text": LINE}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}}}
    r = gemini._post(model, key, body)
    parts = r["candidates"][0]["content"]["parts"]
    blob = next(p["inlineData"] for p in parts if "inlineData" in p)
    pcm, rate = decode_audio(base64.b64decode(blob["data"]), blob.get("mimeType", ""))
    raw = len(pcm) / 2 / rate
    path = f"/tmp/probe_{model}.wav"
    write_wav(path, pcm, rate)
    return raw, trim_silence(path), r.get("usageMetadata") or {}, path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", required=True)
    a = ap.parse_args()
    key = open(a.key_file, encoding="utf-8").read().strip()

    print("listing, as models.list reports it:")
    for m in listing(key):
        name = m.get("name", "").split("/")[-1]
        if "tts" in name:
            print(f"  {name}: methods={m.get('supportedGenerationMethods')}")

    out = {}
    for model in MODELS:
        print(f"\n--- {model}: generateContent")
        try:
            raw, trimmed, usage, path = tts_once(key, model)
        except Exception as e:
            print(f"  FAILED {type(e).__name__}: {e}")
            out[model] = {"error": f"{type(e).__name__}: {e}"}
            continue
        audio = next((d.get("tokenCount") for d in usage.get("candidatesTokensDetails", [])
                      if d.get("modality") == "AUDIO"), None)
        print(f"  audio: {raw:.2f}s as returned, {trimmed:.2f}s after trim_silence")
        print(f"  usageMetadata: {json.dumps(usage, ensure_ascii=False)}")
        if audio:
            print(f"  {audio} audio tokens: {audio / raw:.1f} per second of returned audio, "
                  f"{audio / trimmed:.1f} per second of trimmed audio")
        out[model] = {"raw_seconds": round(raw, 2), "trimmed_seconds": round(trimmed, 2),
                      "audio_tokens": audio, "usage": usage, "wav": path}
    print("\nwrote /tmp/tts_probe.json")
    with open("/tmp/tts_probe.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
