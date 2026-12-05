"""Gemini REST client (text + TTS) and an offline mock backend."""
from __future__ import annotations
import os, time, base64, json, math, struct, urllib.request, urllib.error, wave, re, io

# GEXO_GEMINI_BASE points the client at a stub (a proxy, or a test that has to force a 429 or a
# dead endpoint). It is unset in normal use.
BASE = os.environ.get("GEXO_GEMINI_BASE") or "https://generativelanguage.googleapis.com/v1beta/models/"
VOICES = ["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]
SAMPLE_RATE = 24000


class GeminiError(RuntimeError):
    pass


class QuotaError(GeminiError):
    """HTTP 429. retry_after is the wait the API itself asked for, or None when it gave none
    (an exhausted daily quota never clears by waiting a minute)."""

    def __init__(self, msg, retry_after=None):
        super().__init__(msg)
        self.retry_after = retry_after


_DELAY = re.compile(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"')


def _error(code, body):
    if code == 429:
        m = _DELAY.search(body)
        return QuotaError(f"HTTP 429: {body}", float(m.group(1)) if m else None)
    return GeminiError(f"HTTP {code}: {body}")


def _post(model: str, key: str, body: dict, timeout: int = 20) -> dict:
    req = urllib.request.Request(
        f"{BASE}{model}:generateContent", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise _error(e.code, e.read()[:600].decode("utf-8", "replace"))
    except urllib.error.URLError as e:
        raise GeminiError(f"network: {e.reason}")


MODELS_URL = os.environ.get("GEXO_GEMINI_MODELS_URL") or "https://generativelanguage.googleapis.com/v1beta/models"


def list_models(key: str, timeout: int = 15) -> list:
    """Model names this key can use. Used by the Settings 'test key' button."""
    req = urllib.request.Request(MODELS_URL,
                                 headers={"x-goog-api-key": (key or "").strip()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise GeminiError(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}")
    except urllib.error.URLError as e:
        raise GeminiError(f"network: {e.reason}")
    return [m.get("name", "").split("/")[-1] for m in d.get("models", []) if m.get("name")]


def write_wav(path: str, pcm: bytes, rate: int = SAMPLE_RATE) -> float:
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return len(pcm) / 2 / rate


SCRIPT_PROMPT = """You write short explainer video scripts. Topic: {idea}
Language of all text: {lang_name}. Tone: {tone}. Return ONLY JSON:
{{"title": str, "caption": str (social post caption, 1-2 sentences), "hashtags": [str, ...5],{hook_field}
 "scenes": [{{"title": str (max 6 words), "narration": str (1-3 sentences, spoken), "bullets": [str, ...0-3 short]}}, ...{n} scenes]}}{hook_rules}{note}"""

HOOK_FIELD = '\n "hook": str (the opening line, see the hook rules),'
HOOK_RULES = """

Hook rules. The first scene's narration must START with the hook, one sentence of at most 12 words that makes
a viewer stop scrolling: a surprising fact, a pointed question or a bold claim about the topic. No greeting,
no "in this video", no "today we", no introducing yourself or the topic. The hook is also the "hook" field,
word for word, and the first scene's title is its shortest form (max 6 words). The rest of the first scene
delivers on the hook at once. The last scene ends with one short call to action."""


def build_script_prompt(idea, lang, tone, n_scenes=5, hook=False, note=""):
    return SCRIPT_PROMPT.format(idea=idea, lang_name="Arabic" if lang == "ar" else "English", tone=tone, n=n_scenes,
                                hook_field=HOOK_FIELD if hook else "", hook_rules=HOOK_RULES if hook else "",
                                note=("\n\n" + note) if note else "")


TEXT_FALLBACKS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-flash-latest"]
TTS_FALLBACKS = ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview"]


def pick_available(names, candidates):
    """Which of the models we know how to use this key actually has, in the order we would try them."""
    have = set(names or [])
    return [m for m in candidates if m in have]


_COOL = {}
RETRYABLE = ("HTTP 404", "HTTP 400", "HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "timed out", "network")


def _first_ok(models, call, rounds=3, sleep=time.sleep):
    """Try each model in order; on unavailable/overloaded models move on, then retry the list with backoff."""
    last = None
    for r in range(rounds):
        for m in sorted(models, key=lambda x: _COOL.get(x, 0) > time.time()):  # recently failed models go last
            try:
                return call(m)
            except GeminiError as e:
                last = e
                _COOL[m] = time.time() + 300
                if not any(x in str(e) for x in RETRYABLE):
                    raise
            except OSError as e:  # socket timeouts
                last = GeminiError(f"network: {e}")
                _COOL[m] = time.time() + 300
        sleep(2 ** (r + 1))
    raise last or GeminiError("no model available")


class GeminiBackend:
    def __init__(self, key: str, text_model="", tts_model=""):
        if not key:
            raise GeminiError("missing API key")
        self.key = key.strip()
        self.text_models = ([text_model] if text_model else []) + [m for m in TEXT_FALLBACKS if m != text_model]
        self.tts_models = ([tts_model] if tts_model else []) + [m for m in TTS_FALLBACKS if m != tts_model]

    def script(self, idea: str, lang: str, tone: str, n_scenes: int = 5, hook: bool = False, note: str = "") -> dict:
        prompt = build_script_prompt(idea, lang, tone, n_scenes, hook, note)
        r = _first_ok(self.text_models, lambda m: _post(m, self.key, {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}}))
        try:
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(txt)
        except (KeyError, IndexError, ValueError) as e:
            raise GeminiError(f"bad script response: {e}")

    def tts(self, text: str, voice: str, out_wav: str) -> float:
        r = _first_ok(self.tts_models, lambda m: _post(m, self.key, {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}))
        try:
            data = r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        except (KeyError, IndexError) as e:
            raise GeminiError(f"bad tts response: {e}")
        write_wav(out_wav, base64.b64decode(data))
        return trim_silence(out_wav)


class MockBackend:
    """Offline backend: deterministic script, tone-based speech stand-in with realistic duration."""

    def script(self, idea: str, lang: str, tone: str, n_scenes: int = 5, hook: bool = False, note: str = "") -> dict:
        d = self._script(idea, lang, n_scenes)
        if hook:
            h = (f"هل تعرف لماذا يهم {idea} أكثر مما تتخيل؟" if lang == "ar"
                 else f"Why does {idea} matter more than you think?")
            d["hook"] = h
            sc = d["scenes"][0]
            sc["narration"] = h + " " + sc["narration"]
            sc["title"] = idea if len(idea.split()) <= 6 else " ".join(idea.split()[:6])
        return d

    def _script(self, idea: str, lang: str, n_scenes: int) -> dict:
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


def trim_silence(path: str, thresh: float = 0.01, pad: float = 0.08) -> float:
    """Trim leading/trailing silence of a mono 16-bit wav in place so caption timing matches speech. Returns new duration."""
    with wave.open(path, "rb") as w:
        rate, raw = w.getframerate(), w.readframes(w.getnframes())
    n = len(raw) // 2
    samples = struct.unpack(f"<{n}h", raw[: n * 2])
    lim = int(thresh * 32767)
    first = next((i for i, v in enumerate(samples) if abs(v) > lim), None)
    if first is None:
        return n / rate
    last = n - 1 - next(i for i, v in enumerate(reversed(samples)) if abs(v) > lim)
    a, b = max(0, first - int(pad * rate)), min(n, last + int(pad * rate))
    write_wav(path, raw[a * 2: b * 2], rate)
    return (b - a) / rate
