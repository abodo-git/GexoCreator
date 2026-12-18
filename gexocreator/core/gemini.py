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


class ModelGone(GeminiError):
    """HTTP 404 naming a model: the name this project was recorded with no longer exists.

    It is not a bug and it is not busy - it never comes back. The model is carried on the error so the
    screen can name it and offer the only honest way out, which is the user's choice to re-record."""

    def __init__(self, msg, model=""):
        super().__init__(msg)
        self.model = model


class SpentVoice(GeminiError):
    """الصوت المثبَّت لم يبق له طلب اليوم. ليس عطلاً: الحد يعود في منتصف الليل. ولا معنى لبدء تشغيل
    يعرف أنه سيفشل، فيُقال الوقت بدل أن يُستهلك طلب لمعرفة الشيء نفسه."""

    def __init__(self, msg, model="", retry_after=None):
        super().__init__(msg)
        self.model = model
        self.retry_after = retry_after
        self.per_day = True     # نفس سؤال الحصة اليومية: انتظر، أو حوّل الصوت


class QuotaError(GeminiError):
    """HTTP 429. retry_after is the wait the API itself asked for, or None when it gave none
    (an exhausted daily quota never clears by waiting a minute).

    limit and model are what the 429 itself says, when it says them: the free-tier body reads
    "limit: 10, model: gemini-3.8-flash-tts". That is the only published number for a per-model daily
    cap - the rate-limits page says to read your active limits in AI Studio - so the app learns the cap
    from the refusal instead of guessing at it or burning a day of quota to find it."""

    def __init__(self, msg, retry_after=None, limit=None, model="", per_day=False):
        super().__init__(msg)
        self.retry_after = retry_after
        self.limit = limit
        self.model = model
        self.per_day = per_day      # a daily allowance that comes back at midnight Pacific, not a burst limit


_DELAY = re.compile(r'"retryDelay"\s*:\s*"(?:(\d+)m)?(\d+(?:\.\d+)?)s"')
# The wait also appears in the message text itself - "Please retry in 25m50.38s" - and that survives the
# 600-character cut we take of the body, which the details array often does not.
_WAIT_TEXT = re.compile(r"retry in (?:(\d+)m)?(\d+(?:\.\d+)?)s")
_LIMIT = re.compile(r"limit:\s*(\d+)\s*,\s*model:\s*([\w.\-]+)")


def _wait(body):
    """The wait the API asked for, in seconds, from either place it says it."""
    for rx in (_DELAY, _WAIT_TEXT):
        m = rx.search(body)
        if m:
            return int(m.group(1) or 0) * 60 + float(m.group(2))
    return None


_MODEL_ID = re.compile(r"models/([\w.\-]+)")


def _error(code, body):
    if code == 404:
        m = _MODEL_ID.search(body)
        if m:
            return ModelGone(f"HTTP 404: {body}", model=m.group(1))
        return GeminiError(f"HTTP 404: {body}")
    if code == 429:
        lim = _LIMIT.search(body)
        low = body.lower()
        # الحصة اليومية تُعرف من معرّف المخالفة كما تُعرف من الكلمات: "PerDay" في
        # GenerateRequestsPerDayPerProjectPerModel، و"per day" في نص الرسالة.
        # الاعتماد على الكلمات وحدها يعمل حتى تُصاغ الرسالة غير ذلك، وحينها يفشل
        # في الاتجاه الخطر: يمشي إلى النموذج التالي.
        return QuotaError(f"HTTP 429: {body}", _wait(body),
                          limit=int(lim.group(1)) if lim else None,
                          model=lim.group(2) if lim else "",
                          per_day=("per day" in low or "perday" in low))
    return GeminiError(f"HTTP {code}: {body}")


def _post(model: str, key: str, body: dict, timeout: int = 20) -> dict:
    """One call, with a timeout that is deliberately short.

    Measured 2026-12-06: a default script call on gemini-3.8-flash bills around 765 thinking tokens and
    answered inside a few seconds once; a few minutes later, under load, it did not answer at all in
    55 s on two attempts. So 20 s is short for this model when it is busy, and a timeout here is not a
    fault: it is the signal to try the next model, which is why "timed out" is in RETRYABLE. The reason
    is reported as a timeout rather than as a network error, because those are different problems and
    the user's next action differs: wait for a busy model, or check the connection."""
    req = urllib.request.Request(
        f"{BASE}{model}:generateContent", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise _error(e.code, e.read()[:600].decode("utf-8", "replace"))
    except TimeoutError as e:  # socket.timeout is an OSError, not a URLError, so this needs its own arm
        raise GeminiError(f"timed out after {timeout}s on {model}: {e}")
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):
            raise GeminiError(f"timed out after {timeout}s on {model}: {e.reason}")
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


def _to_mono16(pcm: bytes, channels: int, bits: int) -> bytes:
    """Any PCM width/channel count as mono 16-bit little-endian."""
    ch = max(1, channels)
    step = bits // 8
    if step <= 0:
        raise GeminiError(f"bad tts response: {bits}-bit audio")
    n = len(pcm) // (step * ch)
    if ch == 1 and bits == 16:
        return pcm[: n * 2]
    out = []
    for k in range(n):
        vals = []
        for c in range(ch):
            raw = pcm[(k * ch + c) * step:(k * ch + c + 1) * step]
            if bits == 8:
                vals.append((raw[0] - 128) * 256)
            elif bits == 16:
                vals.append(struct.unpack("<h", raw)[0])
            elif bits == 24:
                v = raw[0] | (raw[1] << 8) | (raw[2] << 16)
                vals.append((v - (1 << 24) if v & 0x800000 else v) >> 8)
            elif bits == 32:
                vals.append(struct.unpack("<i", raw)[0] >> 16)
            else:
                raise GeminiError(f"bad tts response: {bits}-bit audio")
        out.append(int(sum(vals) / ch))
    return struct.pack(f"<{len(out)}h", *[max(-32768, min(32767, v)) for v in out])


def decode_audio(data: bytes, mime: str = "") -> tuple:
    """Audio from an inlineData part as mono 16-bit PCM, plus its sample rate.

    Gemini 3.8 TTS answers a unary request with a complete WAV file, RIFF header and all, while earlier
    TTS models answer with headerless PCM. Wrapping the first in another WAV header plays the 44 header
    bytes as a click and hides the leading silence from trim_silence, which then keeps that silence and
    pulls every caption early. So read the container when there is one, and take the rate from it or from
    the mime type (audio/L16;codec=pcm;rate=24000)."""
    m = re.search(r"rate=(\d+)", mime or "")
    rate = int(m.group(1)) if m else SAMPLE_RATE
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        fmt, pcm, i = None, b"", 12
        while i + 8 <= len(data):
            cid, size = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
            body = data[i + 8:i + 8 + size]
            if cid == b"fmt " and len(body) >= 16:
                fmt = struct.unpack("<HHIIHH", body[:16])
            elif cid == b"data":
                pcm = body
                break
            i += 8 + size + (size & 1)
        if fmt is None:
            raise GeminiError("bad tts response: a WAV with no fmt chunk")
        _, ch, srate, _, _, bits = fmt     # fmt: format, channels, rate, byte rate, block align, bits
        return _to_mono16(pcm or data, ch, bits), srate or rate
    return data, rate


def write_wav(path: str, pcm: bytes, rate: int = SAMPLE_RATE) -> float:
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return len(pcm) / 2 / rate


SCRIPT_PROMPT = """You write short explainer video scripts. Topic: {idea}
Language of all text: {lang_name}. Tone: {tone}. Return ONLY JSON:
{{"title": str (a real title, max 8 words: never the topic repeated back verbatim), "caption": str (social post caption, 1-2 sentences), "hashtags": [str, ...5],{hook_field}
 "scenes": [{{"title": str (max 6 words), "narration": str (1-3 sentences, spoken), "bullets": [str, ...0-3 short]}}, ...{n} scenes]}}{hook_rules}{note}"""

HOOK_FIELD = '\n "hook": str (the opening line, see the hook rules),'
HOOK_RULES = """

Hook rules. The first scene's narration must START with the hook, one sentence of at most 12 words that makes
a viewer stop scrolling: a surprising fact, a pointed question or a bold claim about the topic. No greeting,
no "in this video", no "today we", no introducing yourself or the topic. The hook is also the "hook" field,
word for word, and the first scene's title is its shortest form (max 6 words). The rest of the first scene
delivers on the hook at once. The last scene ends with one short call to action."""


PROOF_PROMPT = """You are a copy editor. The JSON below is the script of a short video in {lang_name}.
Fix ONLY language: spelling, grammar and agreement, and any sentence that is broken or unfinished.
Keep the meaning of every sentence. Keep the same number of scenes, the same keys and the same JSON shape.
Do not add, remove or reorder scenes, do not shorten for style, do not rewrite what is already correct.
Return JSON only, with exactly the same structure.

{payload}
"""


def build_proof_prompt(payload: str, lang: str) -> str:
    return PROOF_PROMPT.format(lang_name="Arabic" if lang == "ar" else "English", payload=payload)


def build_script_prompt(idea, lang, tone, n_scenes=5, hook=False, note=""):
    return SCRIPT_PROMPT.format(idea=idea, lang_name="Arabic" if lang == "ar" else "English", tone=tone, n=n_scenes,
                                hook_field=HOOK_FIELD if hook else "", hook_rules=HOOK_RULES if hook else "",
                                note=("\n\n" + note) if note else "")


# Newest first. A name the key cannot use answers 404 and the next one is tried, so a stale entry costs a
# round trip rather than the run - but it still costs one, inside a walk that retries for up to 90 s, so a
# dead name is a stall rather than an error the user can read. What decides membership is the key's own
# models.list, not a docs page and not a paraphrase of one. Two mistakes worth not repeating, both made on
# 2026-12-08 against this very list:
#
# 1. A 429 is not a dead model. gemini-3.8-flash-tts answered 429 "requests per day limit exceeded on Free
#    Tier" on 2026-12-06 (docs/VERIFICATION.md); it supports generateContent and works, the free tier's ten
#    requests a day were spent. Reading that refusal as a dead name is how a working model gets deleted.
# 2. A name missing from a summary of the list is not missing from the list. gemini-3.1-flash-lite was
#    removed for a day on that reading and put back: it is in the key's list, and nothing has shown it
#    failing.
#
# Being listed is still not the same as answering, so a name earns its place by answering once.
TEXT_FALLBACKS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-latest"]
TTS_FALLBACKS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
# الأصوات التي نعرف كيف نناديها ولم نعد نجرّبها. الاسمان السابقان يحملان تاريخ إيقاف 2026-12-18 على
# https://ai.google.dev/gemini-api/docs/deprecations (قُرئ 2026-12-08)، فبقاؤهما في السلسلة كان يعني
# اسمين يموتان في اليوم نفسه وبديلاً لا يقع على شيء. والاسم الجديد غير مُجرَّب في هذا التطبيق - "مذكور
# في القائمة" ليس "استجاب" - وهو هنا مع ذلك لأن Google نفسها تسمّيه البديل، ولأن البديل الآخر سلسلة من
# اسم واحد. وما تغيّر أن فشله صار مقروءاً: ModelGone، وجملة تسمّيه، وعرض بديل بكلفته، لا وقفة ولا جسم خام.
# ويبقيان معروفين كصوتين حتى لا يصير مشروع سُجّل بأحدهما مشروعاً بلا صوت: يفتح، ويقول صوته، ويأخذ المسار
# نفسه حين يختفي ذلك الصوت.
RETIRED_TTS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
VOICE_MODELS = TTS_FALLBACKS + RETIRED_TTS


def other_tts_model(pinned: str) -> str:
    """The voice model a project could switch to, given the one it is pinned to.

    Only a model we know how to call is offered, and never the one that just refused."""
    for m in TTS_FALLBACKS:
        if m != pinned:
            return m
    return ""


def pick_available(names, candidates):
    """Which of the models we know how to use this key actually has, in the order we would try them."""
    have = set(names or [])
    return [m for m in candidates if m in have]


_COOL = {}          # model -> unix time until which it is benched (a daily refusal names the reset)


def bench(model: str, until: float) -> None:
    """حجز نموذج حتى وقت معيّن. الرفض اليومي يقول متى يعود، والنسيان بعد إعادة تشغيل يعني استهلاك طلب
    لمعرفة الشيء نفسه مرة أخرى."""
    if model:
        _COOL[model] = float(until)


def forget_bench() -> None:
    """مفتاح جديد لا يعرف شيئاً: كل ما هنا تعلّمه التطبيق من رفض مفتاح غيره."""
    _COOL.clear()


def spent_until(model: str, now: float | None = None) -> float:
    """كم ثانية بقي للنموذج محجوزاً، وصفر إن لم يكن محجوزاً."""
    return max(0.0, _COOL.get(model, 0.0) - (now if now is not None else time.time()))


def bench_snapshot(now: float | None = None) -> dict:
    """ما هو محجوز الآن، ليُحفظ: المنتهي لا يُكتب."""
    t = now if now is not None else time.time()
    return {m: u for m, u in _COOL.items() if u > t}
RETRYABLE = ("HTTP 404", "HTTP 400", "HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "timed out", "network")


def _first_ok(models, call, rounds=3, sleep=time.sleep, attempts=None, budget=90.0,
              clock=time.monotonic, notice=None):
    """Try each model in order; on unavailable/overloaded models move on, then retry the list with backoff.

    Two different things bound this walk. Each call has its own timeout (_post, 20 s), which decides when
    one model is too slow. The walk as a whole has `budget` (90 s), which decides when to stop asking.
    Without the second, six models over three rounds at 20 s each is six minutes of a screen that looks
    frozen, and from the user's chair that is indistinguishable from the app hanging. The ceiling here is
    the budget plus at most one call's own timeout, because the budget is checked before each model.

    `attempts` collects every model that was tried, with its wall time and either its reason or ok, so a
    run can say which model answered, how long it took, and what the others said. `notice` is called with
    (model, reason, next_model) the moment a model is given up on, so the screen can say what is
    happening while it happens rather than after.
    """
    t0 = clock()
    last = None
    spent = False
    # كل محاولة تُسجَّل حتى لو لم يمرّر المستدعي قائمة: الخطأ الذي يُرفع هنا هو ما
    # يقرأه من يخبر المستخدم، ولا معنى لخطأ لا يقول ما جُرِّب.
    attempts = [] if attempts is None else attempts
    order = sorted(models, key=lambda x: _COOL.get(x, 0) > time.time())  # recently failed models go last
    for r in range(rounds):
        if spent:
            break
        for i, m in enumerate(order):
            if clock() - t0 >= budget:
                spent = True
                break
            started = clock()
            try:
                out = call(m)
                if attempts is not None:
                    attempts.append({"model": m, "wall": round(clock() - started, 2), "ok": True})
                return out
            except GeminiError as e:
                last = e
                daily = isinstance(e, QuotaError) and e.per_day
                _COOL[m] = time.time() + ((e.retry_after or 86400) if daily else 300)
                if attempts is not None:
                    attempts.append({"model": m, "wall": round(clock() - started, 2),
                                     "reason": str(e)[:300]})
                if notice is not None:
                    notice(m, str(e)[:300], "" if daily else (order[i + 1] if i + 1 < len(order) else ""))
                # الحصة اليومية ليست ازدحاماً: النموذج التالي لا يصلحها، والمشي إليه
                # يستهلك حصة نموذج آخر (الحد لكل نموذج على حدة) ويُخفي السبب.
                if daily or not any(x in str(e) for x in RETRYABLE):
                    # الأسباب ترحل مع الخطأ حتى لو توقف المشي هنا: من يخبر المستخدم يحتاجها.
                    e.attempts = list(attempts or [])
                    raise
            except OSError as e:  # socket timeouts
                last = GeminiError(f"network: {e}")
                _COOL[m] = time.time() + 300
                if attempts is not None:
                    attempts.append({"model": m, "wall": round(clock() - started, 2),
                                     "reason": str(last)[:300]})
                if notice is not None:
                    notice(m, str(last)[:300], order[i + 1] if i + 1 < len(order) else "")
        if not spent:
            sleep(2 ** (r + 1))
    if spent and not isinstance(last, QuotaError):
        # A stated ceiling, not six times the per-call timeout. The wording keeps "timed out" so the
        # error mapping still reaches the user as "overloaded, press Retry", which is what happened.
        last = GeminiError(f"timed out waiting for a model: gave up after {budget:.0f}s"
                           + (f"; last: {last}" if last else ""))
    if last is None:
        last = GeminiError("no model available")
    # the reasons travel with the failure, so a caller that gives up can still say what every model said
    last.attempts = list(attempts or [])
    raise last


def fit_scene_count(d: dict, n_scenes: int) -> dict:
    """Cut the script to the number of scenes the form asked for.

    Measured on a real run (2026-12-06): asked for 2 scenes, the model answered with 3, so the count
    field on the form was a control that did nothing. The prompt still asks for n; this is the part
    that holds. Fewer scenes than asked are left alone, because inventing one is worse than a short
    script and the renderer already handles any count."""
    # Measured 2026-12-18 on a five-scene Arabic run: the model answered with a JSON array instead of the object
    # the prompt asked for, and d.get("scenes") on a list raised AttributeError out of the middle of the
    # pipeline - the run stopped and the card said only "an error occurred". A bare array of scenes is the same
    # information wrapped differently, so it is read as the scenes; anything else that is not an object is
    # refused with a sentence saying what came back.
    if isinstance(d, list):
        d = {"scenes": d}
    if not isinstance(d, dict):
        raise GeminiError(f"the script came back as {type(d).__name__}, not JSON: {str(d)[:120]}")
    scenes = d.get("scenes")
    if isinstance(scenes, list) and n_scenes > 0 and len(scenes) > n_scenes:
        d["scenes"] = scenes[:n_scenes]
    return d


class GeminiBackend:
    def __init__(self, key: str, text_model="", tts_model="", on_fallback=None):
        if not key:
            raise GeminiError("missing API key")
        self.key = key.strip()
        self.text_models = ([text_model] if text_model else []) + [m for m in TEXT_FALLBACKS if m != text_model]
        self.tts_models = ([tts_model] if tts_model else []) + [m for m in TTS_FALLBACKS if m != tts_model]
        self._live = None      # the two lists reconciled against what this key really has, resolved once
        self.last_usage = {}   # the usageMetadata of the last call, plus the model that answered it
        self.usage_calls = []  # every call this backend made, with the model and the tokens it reported
        # called as (model, reason, next_model) when a model is given up on, so the screen can say what
        # is happening while it happens: a fallback the user only learns about afterwards is the same
        # silence that made "why did my script come from 3.6" unanswerable.
        self.on_fallback = on_fallback
        self._pinned_voice = ""  # one video, one voice: set once, never substituted per line

    def pin_voice(self, model: str) -> None:
        """Fix the voice model for this run.

        Measured 2026-12-06: the free tier allows ten requests a day on gemini-3.8-flash-tts, so the
        eleventh line fell back to gemini-3.1-flash-tts-preview and one video ended up with two
        narrators and nothing on screen saying so. A pinned model that is unavailable now stops the
        line with the reason and the wait, and the choice of what to do next is the user's."""
        self._pinned_voice = (model or "").strip()

    @property
    def tts_tag(self) -> str:
        """What the voice cache should treat as this voice's identity: the model that will answer first.
        Without it, switching the TTS model in Settings replayed the old model's audio from the cache."""
        if self._pinned_voice:
            return self._pinned_voice
        try:
            return self._models()[1][0]
        except (GeminiError, OSError, IndexError):
            return self.tts_models[0] if self.tts_models else ""

    def _models(self) -> tuple:
        """What this key actually offers, asked once per backend.

        The hardcoded lists are a seed, not a claim: a name Google retires would otherwise cost a 404 on
        every call, forever, and a name we have never heard of could never be used. If the listing itself
        fails (a proxy, a network blip) we keep the seed rather than refusing to work."""
        if self._live is None:
            try:
                names = list_models(self.key)
            except (GeminiError, OSError):
                names = []
            self._live = (pick_available(names, self.text_models) or self.text_models,
                          pick_available(names, self.tts_models) or self.tts_models)
        return self._live

    def _notice(self, model: str, reason: str, nxt: str) -> None:
        """Tell whoever is watching that this model was given up on and what happens next."""
        if self.on_fallback:
            try:
                self.on_fallback(model, reason, nxt)
            except Exception:
                pass

    def _keep_attempts(self, attempts) -> None:
        """Every model tried, including the one that answered, with its wall time."""
        if not attempts:
            return
        self.last_usage["attempts"] = attempts
        ok = [a for a in attempts if a.get("ok")]
        if ok:
            self.last_usage["wall_s"] = ok[-1]["wall"]

    def _remember(self, kind: str, model: str, r: dict, attempts=None) -> None:
        """What the call cost, from the response itself: the API returns token counts and no price.

        Measured 2026-12-18: the record named the model of every call and timed none of them, so the app could
        not say where a run's first minute went - I had to time the ladder from outside to answer a question
        about the app's own speed. The walk already times every attempt it makes (`wall`), so the seconds kept
        here are that measurement, taken at the call, not a second one taken afterwards."""
        self.last_usage = {"kind": kind, "model": model, **(r.get("usageMetadata") or {})}
        if attempts:
            ok = [a for a in attempts if a.get("ok")]
            if ok:
                self.last_usage["seconds"] = ok[-1].get("wall")
        # The last call used to overwrite the one before it, so the tokens a person paid for existed for a
        # moment and were gone. Every call is kept: this list is what the record prices.
        self.usage_calls.append(dict(self.last_usage))

    def line_again(self, p, i: int) -> str:
        """Ask the writer once more for one scene's narration, after it came back blank.

        One request, one line, the same tone and language: a blank narration is usually a bad roll rather than a
        refusal, and one retry is cheaper than a scene a person sees in the video and cannot hear."""
        sc = p.scenes[i]
        ask = (f"Write only the narration for one scene of a short video, in {'Arabic' if p.lang == 'ar' else 'English'}, "
               f"tone: {p.tone or 'informative'}. The scene is titled \"{sc.title}\" and its points are: "
               + "; ".join(sc.bullets or []) + ". One or two sentences, plain prose, no headings, no quotes.")
        models, _ = self._models()
        said, attempts = {}, []

        def call(m):
            r = _post(m, self.key, {"contents": [{"parts": [{"text": ask}]}]})
            said["model"] = m
            said["usage"] = r
            return r

        r = _first_ok(models, call, attempts=attempts, notice=self._notice)
        self._remember("line_again", said.get("model", ""), said.get("usage") or {}, attempts)
        self._keep_attempts(attempts)
        try:
            return (r["candidates"][0]["content"]["parts"][0]["text"] or "").strip()
        except (KeyError, IndexError) as e:
            raise GeminiError(f"bad line response: {e}")

    def script(self, idea: str, lang: str, tone: str, n_scenes: int = 5, hook: bool = False, note: str = "") -> dict:
        prompt = build_script_prompt(idea, lang, tone, n_scenes, hook, note)
        text_models, _ = self._models()
        said = {}
        attempts = []

        def call(m):
            r = _post(m, self.key, {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"}})
            said["model"] = m
            said["usage"] = r
            return r

        r = _first_ok(text_models, call, attempts=attempts, notice=self._notice)
        self._remember("script", said.get("model", ""), said.get("usage") or {}, attempts)
        self._keep_attempts(attempts)
        try:
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            return fit_scene_count(json.loads(txt), n_scenes)
        except (KeyError, IndexError, ValueError) as e:
            raise GeminiError(f"bad script response: {e}")

    def proofread(self, script: dict, lang: str) -> dict:
        """One language-only pass over the writer's script, before anything is voiced or captioned.

        Measured on a real run: the writer produced "الميالتونين" beside "الميلاتونين" in one scene, "غلباً"
        for "غالباً" and a clause with no verb. A wrong word reaches the voice and the burned captions and
        cannot be fixed afterwards, so the correction has to happen between the two."""
        prompt = build_proof_prompt(json.dumps(script, ensure_ascii=False), lang)
        text_models, _ = self._models()
        said = {}

        def call(m):
            r = _post(m, self.key, {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"}})
            said["model"] = m
            said["usage"] = r
            return r

        attempts = []
        r = _first_ok(text_models, call, attempts=attempts, notice=self._notice)
        self._remember("proofread", said.get("model", ""), said.get("usage") or {}, attempts)
        self._keep_attempts(attempts)
        try:
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(txt.strip().strip("`").replace("json\n", "", 1) if txt.strip().startswith("```") else txt)
        except (KeyError, IndexError, ValueError) as e:
            raise GeminiError(f"bad proofread response: {e}")


    def tts(self, text: str, voice: str, out_wav: str) -> float:
        _, tts_models = self._models()
        said = {}

        def call(m):
            r = _post(m, self.key, {
                "contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}})
            said["model"] = m
            said["usage"] = r
            return r

        attempts = []
        # A pinned voice gets one model and one call: _first_ok would move down the list on a 429, which is
        # how two narrators ended up in one video, and retrying a spent daily quota just waits for nothing.
        r = call(self._pinned_voice) if self._pinned_voice else _first_ok(
            tts_models, call, attempts=attempts, notice=self._notice)
        self._remember("tts", said.get("model", ""), said.get("usage") or {}, attempts)
        self._keep_attempts(attempts)
        try:
            parts = r["candidates"][0]["content"]["parts"]
            blob = next(p["inlineData"] for p in parts if "inlineData" in p)
            data = base64.b64decode(blob["data"])
        except (KeyError, IndexError, StopIteration) as e:
            raise GeminiError(f"bad tts response: {e}")
        pcm, rate = decode_audio(data, blob.get("mimeType", ""))
        write_wav(out_wav, pcm, rate)
        return trim_silence(out_wav)


class MockBackend:
    """Offline backend: deterministic script, tone-based speech stand-in with realistic duration."""

    def proofread(self, script: dict, lang: str) -> dict:
        return script          # the stand-in writer cannot misspell, so there is nothing to correct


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
