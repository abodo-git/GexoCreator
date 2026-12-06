"""Map low-level failures to short messages the user can act on (AR/EN).

Every message says what happened and what to do next. Retry resumes the project from the last
finished scene, so the wording promises that rather than asking for a fresh start."""
from .i18n import t

ERR = {
    "en": {"nokey": "No Gemini API key yet. Add one in Settings, or turn on Demo mode to try the app without one.",
           "key": "The Gemini API key was rejected. Check it in Settings, then press Retry - the run carries on from the last finished scene.",
           "quota_wait": "Gemini is rate limiting this key. It asks for a {seconds} second wait, then press Retry - the scenes already voiced are kept.",
           "quota_reset": "Gemini's daily limit is used up for this key. It comes back at {when} (your time), and the scenes already voiced are kept. The daily allowance is a morning thing, not a rolling one: what is left of it is gone at midnight Pacific and it all returns at {when}.",
           "quota": "Gemini's daily quota looks used up. Waiting will not clear it: check the plan and billing on this key, then press Retry once it resets.",
           "busy": "Gemini is overloaded right now. Press Retry in a moment - the scenes already voiced are kept.",
           "net": "Lost the connection to Gemini. Check the network, then press Retry - the scenes already voiced are kept.",
           "ffmpeg": "ffmpeg is not installed or not on PATH. Install it to render video.",
           "disk": "Could not write to the project folder. Check free space and permissions, then press Retry.",
           "video": "This project has no video yet. Render it first.",
           "other": "Something went wrong"},
    "ar": {"nokey": "لا يوجد مفتاح Gemini بعد. أضفه في الإعدادات أو شغّل الوضع التجريبي لتجربة التطبيق بدونه.",
           "key": "تم رفض مفتاح Gemini. راجعه في الإعدادات ثم اضغط إعادة المحاولة، وتكمل من آخر مشهد جاهز.",
           "quota_wait": "Gemini يحدّ من سرعة الطلبات لهذا المفتاح. يطلب الانتظار {seconds} ثانية ثم اضغط إعادة المحاولة، والمشاهد التي سُجل صوتها محفوظة.",
           "quota_reset": "الحصة اليومية لهذا المفتاح انتهت. تعود في {when} بتوقيتك، والمشاهد التي سُجل صوتها محفوظة. الحصة اليومية ليست متجددة باستمرار: ما يتبقى منها ينتهي عند منتصف الليل بتوقيت المحيط الهادئ، وتعود كاملة في {when}.",
           "quota": "يبدو أن الحصة اليومية لـ Gemini انتهت. الانتظار لن يحلها: راجع خطة المفتاح والفوترة، ثم اضغط إعادة المحاولة بعد تجددها.",
           "busy": "Gemini مشغول الآن. اضغط إعادة المحاولة بعد قليل، والمشاهد التي سُجل صوتها محفوظة.",
           "net": "انقطع الاتصال بـ Gemini. راجع الشبكة ثم اضغط إعادة المحاولة، والمشاهد التي سُجل صوتها محفوظة.",
           "ffmpeg": "ffmpeg غير مثبت أو غير موجود في PATH. ثبّته لتصيير الفيديو.",
           "disk": "تعذر الكتابة في مجلد المشروع. راجع المساحة المتاحة والصلاحيات ثم اضغط إعادة المحاولة.",
           "video": "لا يوجد فيديو لهذا المشروع بعد. صيّره أولا.",
           "other": "حدث خطأ"},
}


def classify(exc) -> str:
    s = str(exc)
    low = s.lower()
    if type(exc).__name__ == "MissingKey" or "missing api key" in low or "no api key" in low:
        return "nokey"
    if "ffmpeg" in low and ("not found" in low or "failed" in low):
        return "ffmpeg"
    if "HTTP 401" in s or "HTTP 403" in s or "API key" in s:
        return "key"
    if getattr(exc, "retry_after", None) is not None:
        return "quota_wait"
    if "HTTP 429" in s or "quota" in low or "rate limit" in low:
        return "quota"
    if "HTTP 503" in s or "HTTP 500" in s or "timed out" in s:
        return "busy"
    if "network" in low or "connection" in low or "getaddrinfo" in low or "urlopen" in low:
        return "net"
    if "permission denied" in low or "no space left" in low or "read-only file system" in low or "errno 13" in low or "errno 28" in low:
        return "disk"
    if isinstance(exc, FileNotFoundError) and (".mp4" in low or "video" in low):
        return "video"
    return "other"


def reset_local(lang="en") -> str:
    """When the daily allowance comes back, in this machine's own timezone.

    Requests per day reset at midnight Pacific, and the app runs on the user's machine, so his local
    clock is the one that matters: the refusal at 09:34 Cairo asked for 25m50s, which is exactly 10:00
    Cairo. "Wait 1550 seconds" is a number nobody converts; "back at 10:00 tomorrow" is a fact."""
    try:
        import datetime as dt
        from zoneinfo import ZoneInfo
        pac = dt.datetime.now(ZoneInfo("America/Los_Angeles"))
        reset = (pac + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        local = reset.astimezone()
        days = (local.date() - dt.datetime.now().astimezone().date()).days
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


def friendly(exc, lang="en") -> str:
    k = classify(exc)
    msg = ERR.get(lang, ERR["en"])[k]
    if k == "quota_wait":
        # Only a spent daily allowance comes back at a clock time. A per-minute burst limit is a short
        # wait and says so in seconds.
        when = reset_local(lang) if getattr(exc, "per_day", False) else ""
        if when:
            return ERR.get(lang, ERR["en"])["quota_reset"].format(when=when)
        msg = msg.format(seconds=int(round(exc.retry_after)))
    return msg if k != "other" else f"{msg}: {str(exc)[:160]}"
