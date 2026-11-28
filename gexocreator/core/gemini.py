"""Gemini REST client (text + TTS) and an offline mock backend."""
from __future__ import annotations
import base64, json, math, struct, urllib.request, urllib.error, wave, re, io

BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
VOICES = ["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]
SAMPLE_RATE = 24000


class GeminiError(RuntimeError):
    pass


def _post(model: str, key: str, body: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(
        f"{BASE}{model}:generateContent", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise GeminiError(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}")
    except urllib.error.URLError as e:
        raise GeminiError(f"network: {e.reason}")


def write_wav(path: str, pcm: bytes, rate: int = SAMPLE_RATE) -> float:
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return len(pcm) / 2 / rate


SCRIPT_PROMPT = """You write short explainer video scripts. Topic: {idea}
Language of all text: {lang_name}. Tone: {tone}. Return ONLY JSON:
{{"title": str, "caption": str (social post caption, 1-2 sentences), "hashtags": [str, ...5],
 "scenes": [{{"title": str (max 6 words), "narration": str (1-3 sentences, spoken), "bullets": [str, ...0-3 short]}}, ...{n} scenes]}}"""


class GeminiBackend:
    def __init__(self, key: str, text_model="gemini-2.5-flash", tts_model="gemini-2.5-flash-preview-tts"):
        if not key:
            raise GeminiError("missing API key")
        self.key, self.text_model, self.tts_model = key, text_model, tts_model

    def script(self, idea: str, lang: str, tone: str, n_scenes: int = 5) -> dict:
        prompt = SCRIPT_PROMPT.format(idea=idea, lang_name="Arabic" if lang == "ar" else "English", tone=tone, n=n_scenes)
        r = _post(self.text_model, self.key, {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}})
        try:
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(txt)
        except (KeyError, IndexError, ValueError) as e:
            raise GeminiError(f"bad script response: {e}")

    def tts(self, text: str, voice: str, out_wav: str) -> float:
        r = _post(self.tts_model, self.key, {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}})
        try:
            data = r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        except (KeyError, IndexError) as e:
            raise GeminiError(f"bad tts response: {e}")
        return write_wav(out_wav, base64.b64decode(data))


class MockBackend:
    """Offline backend: deterministic script, tone-based speech stand-in with realistic duration."""

    def script(self, idea: str, lang: str, tone: str, n_scenes: int = 5) -> dict:
        if lang == "ar":
            heads = ["مقدمة", "الفكرة الأساسية", "كيف يعمل", "نصائح عملية", "الخلاصة"]
            return {"title": idea, "caption": f"{idea}: كل ما تحتاج معرفته في دقيقة.",
                    "hashtags": ["#محتوى", "#تعلم", "#فيديو", "#ذكاء_اصطناعي", "#جيكسو"],
                    "scenes": [{"title": h, "narration": f"{h}. هذا المشهد يشرح جزءا من موضوع {idea} بشكل بسيط وواضح.",
                                "bullets": ["نقطة أولى مهمة", "نقطة ثانية"]} for h in heads[:n_scenes]]}
        heads = ["Why it matters", "The core idea", "How it works", "Practical tips", "Wrap up"]
        return {"title": idea, "caption": f"{idea}: everything you need in one minute.",
                "hashtags": ["#content", "#learn", "#video", "#ai", "#gexo"],
                "scenes": [{"title": h, "narration": f"{h}. This scene explains one part of {idea} in a simple, clear way.",
                            "bullets": ["First key point", "Second key point"]} for h in heads[:n_scenes]]}

    def tts(self, text: str, voice: str, out_wav: str) -> float:
        words = max(1, len(text.split()))
        dur = max(1.5, words * 0.38)
        n = int(dur * SAMPLE_RATE)
        buf = bytearray()
        for i in range(n):
            t = i / SAMPLE_RATE
            env = 0.5 * (1 - math.cos(2 * math.pi * (t * 3.0 % 1.0)))  # syllable-like pulses
            v = int(3500 * env * math.sin(2 * math.pi * 180 * t))
            buf += struct.pack("<h", v)
        return write_wav(out_wav, bytes(buf))
