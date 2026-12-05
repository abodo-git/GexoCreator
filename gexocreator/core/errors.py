"""Map low-level failures to short messages the user can act on (AR/EN)."""
from .i18n import t

ERR = {
    "en": {"key": "The Gemini API key was rejected. Check it in Settings.",
           "quota": "Gemini quota or rate limit reached. Wait a minute and try again.",
           "busy": "Gemini is overloaded right now. Try again shortly.",
           "net": "No network connection to Gemini.",
           "ffmpeg": "ffmpeg is not installed or not on PATH. Install it to render video.",
           "disk": "Could not write to the project folder. Check free space and permissions.",
           "video": "This project has no video yet. Render it first.",
           "other": "Something went wrong"},
    "ar": {"key": "تم رفض مفتاح Gemini. راجعه في الإعدادات.",
           "quota": "تم الوصول لحد الاستخدام في Gemini. انتظر دقيقة وحاول مجددا.",
           "busy": "Gemini مشغول حاليا. حاول بعد قليل.",
           "net": "لا يوجد اتصال بالإنترنت مع Gemini.",
           "ffmpeg": "ffmpeg غير مثبت أو غير موجود في PATH. ثبّته لتصيير الفيديو.",
           "disk": "تعذر الكتابة في مجلد المشروع. راجع المساحة المتاحة والصلاحيات.",
           "video": "لا يوجد فيديو لهذا المشروع بعد. صيّره أولا.",
           "other": "حدث خطأ"},
}


def classify(exc) -> str:
    s = str(exc)
    if "ffmpeg" in s.lower() and ("not found" in s.lower() or "failed" in s.lower()):
        return "ffmpeg"
    if "HTTP 401" in s or "HTTP 403" in s or "API key" in s or "missing API key" in s:
        return "key"
    if "HTTP 429" in s:
        return "quota"
    if "HTTP 503" in s or "HTTP 500" in s or "timed out" in s:
        return "busy"
    if "network" in s:
        return "net"
    low = s.lower()
    if "permission denied" in low or "no space left" in low or "read-only file system" in low or "errno 13" in low or "errno 28" in low:
        return "disk"
    if isinstance(exc, FileNotFoundError) and (".mp4" in low or "video" in low):
        return "video"
    return "other"


def friendly(exc, lang="en") -> str:
    k = classify(exc)
    msg = ERR.get(lang, ERR["en"])[k]
    return msg if k != "other" else f"{msg}: {str(exc)[:160]}"
