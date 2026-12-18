"""Map low-level failures to short messages the user can act on (AR/EN).

Every message says what happened and what to do next. Retry resumes the project from the last
finished scene, so the wording promises that rather than asking for a fresh start."""
import re

from .i18n import t

ERR = {
    "en": {"nokey": "No Gemini API key yet. Add one in Settings, or turn on Demo mode to try the app without one.",
           "bad_request": "Gemini refused the request itself, so pressing Retry changes nothing. Its own words: {why}. The project is kept - open it and press Continue once the script is fixed.",
           "key": "The Gemini API key was rejected. Check it in Settings, then press Retry - the run carries on from the last finished scene.",
           "quota_wait": "Gemini is rate limiting this key. It asks for a {seconds} second wait, then press Retry - the scenes already voiced are kept.",
           "switch_lead": "Would switch to",
           "switch_cost": "Switch: {n} requests, every line.",
           "switch_cost_one": "Switch: 1 request, every line.",
           "switch_cost_none": "Switch: no lines yet, so nothing is re-recorded.",
           "text_switch_cost": "Switch: 1 request, for the whole script.",
           "text_switch_cost_lines": "Switch: {n} requests: the script, then every line voiced again.",
           "text_switch_regen": "The script is written again, so the wording will differ.",
           "text_switch_maybe": "So it may have one too.",
           "text_switch_button": "Switch text model",
           "text_dead_end": "Another text model is chosen in Settings.",
           "switch_cap_known": "Its last refusal said a cap of {cap} a day.",
           "switch_cap_unknown": "Its daily cap is not published.",
           "switch_maybe_wall": "So it may hit the same wall.",
           "switch_maybe_has_one": "So it may have one.",
           "spent_voice": "This voice has no requests left today. It comes back at {when} (your time).",
           "switch_voice": "Switch voice model",
           "quota_reset": "Gemini's daily limit for this key is used up. It comes back at {when} (your time), and the scenes already voiced are kept. The allowance is not rolling: what is left of it ends at midnight Pacific.",
           "quota": "Gemini's daily quota looks used up. Waiting will not clear it: check the plan and billing on this key, then press Retry once it resets.",
           "quota_cap": "This key allows {limit} requests a day for {model}.",
           "model_gone_voice": "The voice this was recorded with is no longer available. Nothing was lost - the lines already voiced are kept, and the export still uses them.",
           "model_gone_text": "The model that writes the script is no longer available: {model}. Pick another text model in Settings.",
           "switch_wont_fit": "That model allows {cap} requests a day and this project has {n} lines, so it cannot record them today.",
           "busy": "Gemini is overloaded right now. Press Retry in a moment - the scenes already voiced are kept.",
           "net": "Lost the connection to Gemini. Check the network, then press Retry - the scenes already voiced are kept.",
           "ffmpeg": "ffmpeg is not installed or not on PATH. Install it to render video.",
           "disk": "Could not write to the project folder. Check free space and permissions, then press Retry.",
           "video": "This project has no video yet. Render it first.",
           "other": "Something went wrong"},
    "ar": {"nokey": "لا يوجد مفتاح Gemini بعد. أضفه في الإعدادات أو شغّل الوضع التجريبي لتجربة التطبيق بدونه.",
           "bad_request": "رفض Gemini الطلب نفسه، فالضغط على إعادة المحاولة لن يغيّر شيئاً. بكلماته: {why}. المشروع محفوظ - افتحه واضغط متابعة بعد إصلاح النص.",
           "key": "تم رفض مفتاح Gemini. راجعه في الإعدادات ثم اضغط إعادة المحاولة، وتكمل من آخر مشهد جاهز.",
           "quota_wait": "Gemini يحدّ من سرعة الطلبات لهذا المفتاح. يطلب الانتظار {seconds} ثانية ثم اضغط إعادة المحاولة، والمشاهد التي سُجل صوتها محفوظة.",
           "switch_known": "التحويل الكامل للمشروع إلى {model} يعيد تسجيل كل سطر: {n} طلبات. آخر مرة رفض فيها {model} قال إن حده {cap} في اليوم.",
           "switch_unknown": "التحويل الكامل للمشروع إلى {model} يعيد تسجيل كل سطر: {n} طلبات. حده اليومي غير منشور، فقد يصطدم بنفس الحد.",
           "switch_voice": "تحويل موديل الصوت",
           "switch_lead": "التحويل إلى",
           "switch_cost": "التحويل: {n} طلبات لكل سطر.",
           "switch_cost_one": "التحويل: طلب واحد لكل سطر.",
           "switch_cost_none": "التحويل: لا سطور بعد، فلا شيء يُعاد تسجيله.",
           "text_switch_cost": "التحويل: طلب واحد للنص كله.",
           "text_switch_cost_lines": "التحويل: {n} طلبات: النص، ثم كل سطر بصوت جديد.",
           "text_switch_regen": "يُكتب السيناريو من جديد، فقد تختلف الصياغة.",
           "text_switch_maybe": "فقد يكون له حد أيضاً.",
           "text_switch_button": "تحويل موديل النص",
           "text_dead_end": "موديل النص الآخر يُختار في الإعدادات.",
           "switch_cap_known": "آخر رفض منه ذكر حدا {cap} في اليوم.",
           "switch_cap_unknown": "حده اليومي غير منشور.",
           "switch_maybe_wall": "فقد يصطدم بنفس الحد.",
           "switch_maybe_has_one": "فقد يكون له حد.",
           "spent_voice": "لا طلبات لهذا الصوت اليوم. تعود في {when}.",
           "quota_reset": "الحصة اليومية لهذا المفتاح انتهت. تعود في {when} بتوقيتك، والمشاهد التي سُجل صوتها محفوظة. الحصة ليست متجددة: ما يتبقى منها ينتهي عند منتصف الليل بتوقيت المحيط الهادئ.",
           "quota": "يبدو أن الحصة اليومية لـ Gemini انتهت. الانتظار لن يحلها: راجع خطة المفتاح والفوترة، ثم اضغط إعادة المحاولة بعد تجددها.",
           "quota_cap": "هذا المفتاح يعمل بـ {limit} طلبات في اليوم للنموذج الحالي.",
           "model_gone_voice": "الصوت الذي سُجّل به هذا المشروع لم يعد متاحاً. لم يضع شيء - السطور التي سُجّل صوتها محفوظة، والتصدير يستخدمها.",
           "model_gone_text": "النموذج الذي يكتب النص لم يعد متاحاً: {model}. اختر موديل نص آخر في الإعدادات.",
           "switch_wont_fit": "حدّه {cap} طلباً في اليوم وهذا المشروع {n} سطراً، فلا يستطيع تسجيلها اليوم.",
           "busy": "Gemini مشغول الآن. اضغط إعادة المحاولة بعد قليل، والمشاهد التي سُجل صوتها محفوظة.",
           "net": "انقطع الاتصال بـ Gemini. راجع الشبكة ثم اضغط إعادة المحاولة، والمشاهد التي سُجل صوتها محفوظة.",
           "ffmpeg": "ffmpeg غير مثبت أو غير موجود في PATH. ثبّته لتصيير الفيديو.",
           "disk": "تعذر الكتابة في مجلد المشروع. راجع المساحة المتاحة والصلاحيات ثم اضغط إعادة المحاولة.",
           "video": "لا يوجد فيديو لهذا المشروع بعد. صيّره أولا.",
           "other": "حدث خطأ"},
}


def classify(exc) -> str:
    if type(exc).__name__ == "SpentVoice":
        return "spent_voice"
    s = str(exc)
    low = s.lower()
    if type(exc).__name__ == "MissingKey" or "missing api key" in low or "no api key" in low:
        return "nokey"
    if "ffmpeg" in low and ("not found" in low or "failed" in low):
        return "ffmpeg"
    if "HTTP 401" in s or "HTTP 403" in s or "API key" in s:
        return "key"
    if type(exc).__name__ == "ModelGone" or ("HTTP 404" in s and "is not found for api version" in low):
        return "model_gone"
    if getattr(exc, "retry_after", None) is not None:
        return "quota_wait"
    if "HTTP 429" in s or "quota" in low or "rate limit" in low:
        return "quota"
    if "HTTP 400" in s or "invalid_argument" in low:
        # Measured 2026-12-18: the voice call answered HTTP 400 "Input string cannot be empty", and the card
        # said only "an error occurred" because no kind matched a request the API refused on its content.
        return "bad_request"
    if "HTTP 503" in s or "HTTP 500" in s or "timed out" in s:
        return "busy"
    if "network" in low or "connection" in low or "getaddrinfo" in low or "urlopen" in low:
        return "net"
    if "permission denied" in low or "no space left" in low or "read-only file system" in low or "errno 13" in low or "errno 28" in low:
        return "disk"
    if isinstance(exc, FileNotFoundError) and (".mp4" in low or "video" in low):
        return "video"
    return "other"


def reset_local(lang="en", now=None, tz=None) -> str:
    """When the daily allowance comes back, in this machine's own timezone.

    Requests per day reset at midnight Pacific, and the app runs on the user's machine, so his local
    clock is the one that matters: the refusal at 09:34 Cairo asked for 25m50s, which is exactly 10:00
    Cairo. "Wait 1550 seconds" is a number nobody converts; "back at 10:00 tomorrow" is a fact.

    `now` and `tz` are for testing only: they pin the instant and the zone. Without them the answer
    depends on the clock and the timezone of the machine that runs it, which is right for the app and
    useless as an assertion. A UI test read `assert "10:00" in text`, which is Cairo in December, and
    went red on the CI runner, which is UTC and therefore says 08:00. Neither the app nor the runner
    was wrong; the test had baked one machine's clock into it."""
    try:
        import datetime as dt
        from zoneinfo import ZoneInfo
        now = now or dt.datetime.now(dt.timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=dt.timezone.utc)
        if isinstance(tz, str):
            tz = ZoneInfo(tz)
        pac = now.astimezone(ZoneInfo("America/Los_Angeles"))
        reset = (pac + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        local = reset.astimezone(tz)
        days = (local.date() - now.astimezone(tz).date()).days
        when = local.strftime("%H:%M")
        if days <= 0:
            day = "today" if lang == "en" else "اليوم"
        elif days == 1:
            day = "tomorrow" if lang == "en" else "غدا"
        else:
            day = local.strftime("%d %b")
        return f"{when} {day}"
    except Exception:
        return ""


def fallback_reason(reason: str) -> str:
    """Which kind of refusal this is, from the text the model gave. The user's next move differs: a busy
    model is worth waiting for, a spent quota is not, and a name that does not exist never comes back."""
    low = (reason or "").lower()
    if "timed out" in low:
        return "slow"
    if "429" in low or "quota" in low or "resource_exhausted" in low:
        return "quota"
    if "404" in low or "not found" in low or "400" in low:
        return "missing"
    if "503" in low or "500" in low or "502" in low or "504" in low or "high demand" in low:
        return "busy"
    return "refused"


_WHY = {
    "en": {"busy": "The model asked for is busy right now",
           "slow": "The model asked for is slow to answer",
           "quota": "The model asked for has no daily quota left",
           "missing": "The model asked for is not available to this key",
           "refused": "The model asked for refused the request",
           "none": "No other model to try"},
    "ar": {"busy": "الموديل المطلوب مشغول الآن",
           "slow": "الموديل المطلوب بطيء في الرد",
           "quota": "الحصة اليومية للموديل انتهت",
           "missing": "الموديل المطلوب غير متاح لهذا المفتاح",
           "refused": "الموديل المطلوب رفض الطلب",
           "none": "لا يوجد موديل بديل"},
}


def fallback_notice(model: str, reason: str, nxt: str, lang: str = "en") -> str:
    """What the screen says while a model is being swapped, in the user's language.

    Two lines, not one sentence: the reason gets its noun in Arabic, and the two model ids sit on their
    own line where a bidi run cannot reorder them around Arabic words. A bare id on the same line as
    Arabic text is the exact shape that scrambles, and an id with no lead-in means nothing anyway.
    """
    words = _WHY.get(lang, _WHY["en"])
    why = words.get(fallback_reason(reason), words["refused"])
    return f"{why}\n{model} → {nxt}" if nxt else f"{why}\n{model} → {words['none']}"


def _model_named(exc) -> str:
    """The model id the refusal named, whether the error carries it or only spells it in the text."""
    said = getattr(exc, "model", "") or ""
    if said:
        return said
    m = re.search(r"models/([\w.\-]+)", str(exc))
    return m.group(1) if m else ""


def friendly(exc, lang="en") -> str:
    k = classify(exc)
    if k == "spent_voice":
        # الصوت لا يُسمّى هنا: اسمه مكانه سطر العرض، وهذا السطر يقول متى يعود.
        return ERR.get(lang, ERR["en"])["spent_voice"].format(when=reset_local(lang))
    if k == "model_gone":
        # الصوت لا يُسمّى هنا: الاسم مكانه سطر مستقل في العرض، وهناك لا ينكسر في منتصفه. والنص لا صوت
        # له ولا عرض، فتبقى الجملة تسمّيه وتقول أين يُختار غيره.
        from .gemini import VOICE_MODELS
        words = ERR.get(lang, ERR["en"])
        model = _model_named(exc)
        if model in VOICE_MODELS:
            return words["model_gone_voice"]
        return words["model_gone_text"].format(model=model)
    log_error(exc, k)
    msg = ERR.get(lang, ERR["en"])[k]
    if k == "quota_wait":
        # Only a spent daily allowance comes back at a clock time. A per-minute burst limit is a short
        # wait and says so in seconds.
        when = reset_local(lang) if getattr(exc, "per_day", False) else ""
        if when:
            return _with_cap(ERR.get(lang, ERR["en"])["quota_reset"].format(when=when), exc, lang)
        msg = msg.format(seconds=int(round(exc.retry_after)))
    if k == "bad_request":
        # The one kind whose sentence carries the API's own words: a refusal about the content is the only
        # place those words say something the person can act on ("Input string cannot be empty").
        why = " ".join(str(exc).split())[:200]
        msg = msg.format(why=why)
    if k in ("quota", "quota_wait"):
        msg = _with_cap(msg, exc, lang)
    # The card never carries the exception's own words. Measured on the browser gate: an internal
    # RuntimeError printed itself into an Arabic card as "حدث خطأ: no voice model could read this project
    # today", which reads as a program that broke rather than one that ran out of a daily allowance. The
    # sentence says what happened and what to do; the detail is in the log.
    return msg


LOG_MAX_BYTES = 1_000_000    # one file this size, then the older one rolls aside: measured 2.2 MB unbounded


def _roll(target: str) -> None:
    """Move the log aside once so the next write starts fresh, keeping exactly one previous file.

    Measured 2026-12-17: the log had grown to 2.2 MB with nothing to stop it - a slow defect, since every
    failure a person wants to read sits under months of history. Truncating would throw the evidence away;
    piling up generations would move the same problem to a directory. One previous file is the whole rule."""
    import os
    try:
        if os.path.getsize(target) < LOG_MAX_BYTES:
            return
        os.replace(target, target[:-4] + ".1.log")   # "errors.log" -> "errors.1.log"
    except OSError:
        pass        # a log that cannot roll is still a log: the write below is what matters


def log_error(exc, kind: str = "") -> str:
    """Write the technical detail of a failure where a person can read it, and return where.

    A card is a sentence for the user; this is the other half of the same event. It never raises: a failure
    to log must not turn one visible problem into two."""
    import datetime as dt
    import traceback
    try:
        from .config import path
        target = path("errors.log")
        _roll(target)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        body = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-2000:]
        with open(target, "a", encoding="utf-8") as f:
            f.write(f"{stamp} [{kind or 'error'}] {type(exc).__name__}: {str(exc)[:500]}\n{body}\n")
        return target
    except Exception:
        return ""


def _with_cap(msg: str, exc, lang: str) -> str:
    """The 429 names the cap and the model, so the sentence can too instead of making the user guess."""
    limit, model = getattr(exc, "limit", None), getattr(exc, "model", "") or ""
    if not limit or not model:
        return msg
    return f"{msg} {ERR.get(lang, ERR['en'])['quota_cap'].format(limit=limit, model=model)}"


def switch_offer(exc, scenes, pinned: str, caps=None, lang: str = "en", spent=()) -> dict:
    """What switching this project to another voice model would cost, in words, or {} when there is
    nothing honest to offer.

    Only a spent daily allowance on a pinned voice is a switch question: a per-minute burst limit is a
    short wait, and a project with no pinned model has nothing to switch from. The request count is every
    line, because a project-wide switch re-records all of them - that is the point of it, and it is the
    number that decides whether the other model's cap can take it."""
    from .gemini import TTS_FALLBACKS, VOICE_MODELS

    kind = classify(exc)
    if kind == "quota_wait":
        if not getattr(exc, "per_day", False):
            return {}
    elif kind == "spent_voice":
        pass        # الصوت المنتهي نفس سؤال الحصة: انتظر، أو حوّل المشروع إلى الصوت الآخر
    elif kind == "model_gone":
        # A retired model is a switch question only when a voice model went: a text model has no voice
        # to re-record, and offering one would be inventing work.
        if _model_named(exc) not in VOICE_MODELS:
            return {}
    else:
        return {}
    if not pinned:
        return {}
    # النموذج الذي رفض هو ما يحدّد نوع السؤال، لا ما ثُبّت عليه المشروع: مشروع مثبّت على صوت يمكن أن
    # يرفضه النص (الحصة واحدة للمفتاح). وتحويل الصوت لا يمسّ نداء النص الذي فشل، فلا يُعرض.
    failed = getattr(exc, "model", "") or pinned
    if failed not in VOICE_MODELS or pinned not in VOICE_MODELS:
        return {}
    # The offer must not point at a voice that is already spent for the day: pressing it would refuse
    # again, which is the second wall this offer exists to avoid. Measured on the browser gate: the card
    # offered «التحويل إلى gemini-3.8-flash-tts» when that was the voice that had just refused, because
    # the automatic switch had moved the project to the other one first. Same rule as the text offer.
    # `spent` is the day's bench as the caller knows it, not gemini's _COOL: that dict also holds the
    # short cooldown a failed model gets, and treating a cooldown as "gone for the day" made the card
    # offer nothing at all. Measured: a 404 from one voice then offered no switch, when the other voice
    # was live and the whole point of the offer was to reach it.
    other = next((m for m in TTS_FALLBACKS if m != pinned and m not in set(spent or ())), "")
    if not other:
        return {}
    n = len(scenes or [])
    cap = (caps or {}).get(other)
    words = ERR.get(lang, ERR["en"])
    # Short lines, not one paragraph: at 360 a long sentence wraps and its last line can end on a single
    # word, and the clock string inside it changes length every day. Each line here fits on one.
    # The model name is its own line: it has no spaces, so it cannot wrap and cannot leave one word alone.
    # A bare id means nothing on its own, so it gets a lead-in. The lead and the id are separate lines
    # because "Would switch to <id>" does not fit one line at 360 and the id would be left alone on the last.
    fits = cap is None or n <= cap
    # سطر واحد ليس "طلبات": المشروع ذو المشهد الواحد قال "Switch: 1 requests" على الشاشة.
    # مشروع بلا سطور: "0 requests, every line" يتناقض مع نفسه ويقرأ كعطل في النسخة. الزر يبقى، لأن
    # التحويل يفتح التشغيل الآن بدل الغد، لكن السطر يقول الثمن الحقيقي: لا شيء يُعاد تسجيله بعد.
    if n == 0:
        cost = words["switch_cost_none"]
    else:
        cost = words["switch_cost_one"] if n == 1 else words["switch_cost"].format(n=n)
    lines = [words["switch_lead"], other, cost]
    if cap and not fits:
        # Offering a button that must die partway leaves the project in two voices, which is the exact
        # outcome the pin exists to prevent. Say it does not fit instead.
        lines += [words["switch_wont_fit"].format(cap=cap, n=n)]
    elif cap:
        lines += [words["switch_cap_known"].format(cap=cap)]
    else:
        # "نفس الحد" تعود إلى حد رآه القارئ في بطاقة الحصة؛ على بطاقة النموذج المسحوب لم ير شيئاً.
        lines += [words["switch_cap_unknown"],
                  words["switch_maybe_wall"] if kind == "quota_wait" else words["switch_maybe_has_one"]]
    return {"model": other, "requests": n, "cap": cap, "lines": lines, "text": " ".join(lines),
            "button": words["switch_voice"] if fits else ""}


def _other_text_model(exc, available) -> str:
    """The text model a switch could honestly point at, or "".

    One place for the question, because the offer and the dead-end sentence must agree: the offer shows a
    button only when this returns a model, and the sentence appears only when it does not."""
    from .gemini import TEXT_FALLBACKS, spent_until

    failed = _model_named(exc)
    if failed not in TEXT_FALLBACKS:
        return ""
    pool = [m for m in (available or TEXT_FALLBACKS) if m in TEXT_FALLBACKS and m != failed]
    return next((m for m in pool if not spent_until(m)), "")


def text_dead_end(exc, lang: str = "en", available=None) -> str:
    """The line a spent text model gets when no other text model is left to switch to, or "".

    The card has no Settings button any more - that button opened the same view the bottom bar already
    opens, and a second door to the same room is not a way out. So the sentence that says where another
    model is chosen has to live on the card, and it says when this one comes back, because a card whose
    only button re-runs the same refusal reads as if the app has given up on the reader."""
    from .gemini import TEXT_FALLBACKS

    if classify(exc) != "quota_wait" or not getattr(exc, "per_day", False):
        return ""
    if _model_named(exc) not in TEXT_FALLBACKS:
        return ""
    if _other_text_model(exc, available):
        return ""          # a real offer exists; this sentence would contradict its button
    return ERR.get(lang, ERR["en"])["text_dead_end"]


def text_switch_offer(exc, caps=None, lang: str = "en", available=None, lines_now: int = 0) -> dict:
    """What switching this project to another TEXT model would cost, or {} when there is nothing honest.

    A text model that is spent is a different question from a voice: nothing is re-recorded, the script is
    written again from scratch, so the words will differ. That is why the offer says so instead of calling
    itself a retry - a retry would promise the same script, and the app cannot deliver the same script.

    An offer needs somewhere to go: a different text model that the key can actually use and that is not
    already spent today. Offering a switch to the model that just refused is the same dead end wearing a
    different coat."""
    if classify(exc) != "quota_wait" or not getattr(exc, "per_day", False):
        return {}
    other = _other_text_model(exc, available)
    if not other:
        return {}
    words = ERR.get(lang, ERR["en"])
    cap = (caps or {}).get(other)
    # الثمن الحقيقي: طلب للنص، ثم كل سطر يُسجَّل من جديد. مفتاح الذاكرة الصوتية هو نص السطر، فالصياغة
    # الجديدة تعني أن كل سطر يفقد صوته المحفوظ. قول "طلب واحد" لمشروع له سطور يخفي معظم الفاتورة.
    n = 1 + max(0, int(lines_now or 0))
    cost = words["text_switch_cost"] if lines_now <= 0 else words["text_switch_cost_lines"].format(n=n)
    lines = [words["switch_lead"], other, cost]
    if cap:
        lines.append(words["switch_cap_known"].format(cap=cap))
    else:
        lines += [words["switch_cap_unknown"], words["text_switch_maybe"]]
    # سطر العاقبة ملاصق للزر: الزر نفسه قصير ("تحويل موديل النص")، فالسطر فوقه هو ما يقول إن النص
    # يُكتب من جديد. لو فصله سطر الثمن أو الحدّ عن الزر لصار الزر يحتاج أن يحمل المعنى كله.
    lines.append(words["text_switch_regen"])
    return {"model": other, "requests": n, "cap": cap, "lines": lines, "text": " ".join(lines),
            "button": words["text_switch_button"]}
