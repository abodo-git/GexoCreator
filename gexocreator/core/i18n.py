"""AR/EN strings. UI looks up by key; missing keys fall back to English then the key."""
STRINGS = {
    "en": {
        "app": "GexoCreator", "dashboard": "Dashboard", "new_project": "New project", "projects": "Projects",
        "publish": "Publish", "settings": "Settings", "idea": "Your idea", "language": "Content language",
        "generate": "Generate video", "script": "Script", "voice": "Voice", "video": "Video",
        "api_key": "Gemini API key", "save": "Save", "ui_language": "App language", "aspect": "Aspect ratio",
        "tone": "Tone", "scenes": "Scenes", "add_scene": "Add scene", "delete_scene": "Delete scene", "delete_scene_confirm": "Remove this scene from the video?", "last_scene": "Keep at least one scene.", "tone_informative": "Informative", "tone_energetic": "Energetic", "tone_friendly": "Friendly", "tone_serious": "Serious", "broken_project": "Unreadable project", "broken_hint": "the file is damaged, delete it", "stage": "Stage", "ready": "Ready", "working": "Working...", "open": "Open",
        "export": "Export pack", "remind": "Remind me", "direct": "Direct publish", "linked": "Linked",
        "not_linked": "Not linked", "no_projects": "No projects yet", "done": "Done", "error": "Error",
        "need_key": "Add your Gemini API key in Settings, or use demo mode.", "demo": "Demo mode (no API key)",
        "stage_new": "New", "stage_script": "Script", "stage_voice": "Voice", "stage_video": "Video ready", "exported": "Exported", "image": "Background picture path (optional)", "logo": "Logo image path (optional)", "host": "Render host URL (optional)", "host_token": "Render host token", "schedule": "Schedule", "when": "Publish at", "when_hint": "YYYY-MM-DD HH:MM", "scheduled": "Scheduled", "scheduled_posts": "Scheduled posts", "canceled": "Canceled", "bad_time": "Invalid time", "edit": "Edit scenes", "rerender": "Re-render", "scene": "Scene", "narration": "Narration", "bullets": "Bullets (one per line)", "link": "Link account", "cancel": "Cancel", "link_help": "Credentials are stored on this device only.", "posted": "Posted", "post_failed": "the post was not accepted", "post_auth": "the account rejected the login, relink it", "post_net": "no connection to the platform", "warn_caption": "caption is longer than {limit} characters, {lost} will be cut", "warn_tags": "{dropped} hashtags dropped to fit {limit} characters", "warn_tag": "{dropped} hashtag dropped to fit {limit} characters", "warn_aspect": "the video is {aspect}, {platform} prefers {ok}", "warn_length": "the video is {seconds}s, {platform} allows {max}s",
        "play": "Play", "more": "More", "duplicate": "Duplicate", "delete": "Delete", "delete_confirm": "Delete this project and its files?", "deleted": "Project deleted", "duplicated": "Copied", "text_model": "Text model (blank = auto)", "tts_model": "Voice model (blank = auto)", "test_key": "Test key", "key_ok": "Key works: {n} models available", "key_missing": "Add your Gemini API key first.", "open_folder": "Open folder", "caption": "Post caption", "no_video": "No video yet. Generate the video first.", "open_failed": "Could not open", "step_script": "Writing script", "step_voice": "Recording voice", "step_video": "Rendering video", "queued": "Queued on the host", "interrupted": "The render host restarted while this job was rendering.", "resubmit": "Send again", "rerender_host": "Re-render on host",
    },
    "ar": {
        "app": "جيكسو كرييتور", "dashboard": "لوحة التحكم", "new_project": "مشروع جديد", "projects": "المشاريع",
        "publish": "النشر", "settings": "الإعدادات", "idea": "فكرتك", "language": "لغة المحتوى",
        "generate": "إنشاء الفيديو", "script": "السيناريو", "voice": "الصوت", "video": "الفيديو",
        "api_key": "مفتاح Gemini API", "save": "حفظ", "ui_language": "لغة التطبيق", "aspect": "أبعاد الفيديو",
        "tone": "الأسلوب", "scenes": "عدد المشاهد", "add_scene": "إضافة مشهد", "delete_scene": "حذف المشهد", "delete_scene_confirm": "إزالة هذا المشهد من الفيديو؟", "last_scene": "اترك مشهدا واحدا على الأقل.", "tone_informative": "معلوماتي", "tone_energetic": "حماسي", "tone_friendly": "ودود", "tone_serious": "رسمي", "broken_project": "مشروع غير مقروء", "broken_hint": "الملف تالف، يمكنك حذفه", "stage": "المرحلة", "ready": "جاهز", "working": "جارٍ العمل...", "open": "فتح",
        "export": "حزمة التصدير", "remind": "ذكّرني", "direct": "نشر مباشر", "linked": "مربوط",
        "not_linked": "غير مربوط", "no_projects": "لا توجد مشاريع بعد", "done": "تم", "error": "خطأ",
        "need_key": "أضف مفتاح Gemini في الإعدادات أو استخدم الوضع التجريبي.", "demo": "الوضع التجريبي (بدون مفتاح)",
        "stage_new": "جديد", "stage_script": "سيناريو", "stage_voice": "صوت", "stage_video": "الفيديو جاهز", "exported": "تم التصدير", "image": "مسار صورة الخلفية (اختياري)", "logo": "مسار صورة الشعار (اختياري)", "host": "عنوان خادم التصيير (اختياري)", "host_token": "رمز خادم التصيير", "schedule": "جدولة", "when": "وقت النشر", "when_hint": "YYYY-MM-DD HH:MM", "scheduled": "تمت الجدولة", "scheduled_posts": "منشورات مجدولة", "canceled": "تم الإلغاء", "bad_time": "وقت غير صالح", "edit": "تعديل المشاهد", "rerender": "إعادة التصيير", "scene": "مشهد", "narration": "التعليق الصوتي", "bullets": "النقاط (كل نقطة في سطر)", "link": "ربط الحساب", "cancel": "إلغاء", "link_help": "تُحفظ البيانات على هذا الجهاز فقط.", "posted": "تم النشر", "post_failed": "لم يقبل الموقع النشر", "post_auth": "رفض الحساب تسجيل الدخول، أعد ربطه", "post_net": "لا يوجد اتصال بالموقع", "warn_caption": "نص المنشور أطول من {limit} حرفًا وسيُحذف منه {lost}", "warn_tags": "سيُحذف {dropped} وسمًا ليلائم {limit} حرفًا", "warn_tag": "سيُحذف وسم واحد ليلائم {limit} حرفًا", "warn_aspect": "الفيديو {aspect} و{platform} يفضّل {ok}", "warn_length": "الفيديو {seconds} ثانية و{platform} يسمح بـ{max} ثانية",
        "play": "تشغيل", "more": "المزيد", "duplicate": "نسخ", "delete": "حذف", "delete_confirm": "حذف هذا المشروع وملفاته؟", "deleted": "تم حذف المشروع", "duplicated": "تم النسخ", "text_model": "موديل النص (اتركه فارغا للتلقائي)", "tts_model": "موديل الصوت (اتركه فارغا للتلقائي)", "test_key": "اختبار المفتاح", "key_ok": "المفتاح يعمل: {n} موديل متاح", "key_missing": "أضف مفتاح Gemini أولا.", "open_folder": "فتح المجلد", "caption": "نص المنشور", "no_video": "لا يوجد فيديو بعد. أنشئ الفيديو أولاً.", "open_failed": "تعذر الفتح", "step_script": "كتابة السيناريو", "step_voice": "تسجيل الصوت", "step_video": "تصيير الفيديو", "queued": "في انتظار الخادم", "interrupted": "أُعيد تشغيل خادم التصيير أثناء تنفيذ المهمة.", "resubmit": "إعادة الإرسال", "rerender_host": "إعادة التصيير على الخادم",
    },
}


def t(lang: str, key: str) -> str:
    return STRINGS.get(lang, {}).get(key) or STRINGS["en"].get(key) or key


def is_rtl(lang: str) -> bool:
    return lang == "ar"
