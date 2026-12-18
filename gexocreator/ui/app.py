"""Flet app. Views: projects, new project, publish, settings. AR/EN with RTL."""
from __future__ import annotations
import asyncio
import datetime as dt, copy, glob, json, os, shutil, subprocess, sys, threading, uuid
import flet as ft
from ..core import config, stopped
from ..core.i18n import t, is_rtl
from ..core.errors import classify, fallback_notice, friendly, switch_offer, text_dead_end, text_switch_offer
from ..core.project import Project, Scene
from ..core.pipeline import run_all, render_variant, MissingKey
from ..core.gemini import VOICES, QuotaError, SpentVoice, bench, bench_snapshot, forget_bench, spent_until
from ..publish.platforms import PLATFORMS, platform_name
from ..publish import manager, scheduler, export as publish_export
from ..core import atomic, naming

# Every kind a check can carry, and the sentence that says it. One map, one place: the export line and the
# tests used to keep their own copies of this and the copies drifted.
WARN_KEYS = {"aspect": "warn_aspect", "length": "warn_length", "caption": "warn_caption",
             "tags": "warn_tags", "video": "warn_video", "cover": "warn_cover",
             "length_unknown": "warn_length_unknown", "reminder": "warn_reminder",
             "verify_unrecorded": "warn_verify_unrecorded",
             "link_unrecorded": "warn_link_unrecorded",
             # a post the app could not confirm: the same sentence the row carries, because a pack read a week
             # later must say it too
             "post_uncertain": "post_uncertain"}


def warning_sentence(check, lang, platform):
    """One check, one sentence a person can read - and never an invented one.

    A kind this map does not know used to fall through to the LENGTH wording and then be formatted with that
    check's own fields: a check without seconds and max raised KeyError inside the click handler (its try
    wraps publish, not the line building), and one that carried them told the user about a length problem
    that did not exist. An unknown warning is still a warning, so it gets a neutral sentence in the user's own
    language - it must never read as a pass, and the raw check kind is not something to show a user."""
    kind = check.get("kind")
    key = WARN_KEYS.get(kind)
    if key is None:
        return t(lang, "warn_unknown")
    if kind == "tags" and check.get("dropped") == 1:
        key = "warn_tag"
    fields = {k: v for k, v in check.items() if k != "kind"}
    return t(lang, key).format(platform=platform, **fields)


def export_line(status, checks, lang, platform):
    """What the export line says, in the order a person reads it.

    A pack with no video used to lead with the status word and append the warning: "Telegram: Exported - the
    video file is missing, so this pack has nothing to post". Both halves are true, but the first word is the
    claim, and a line that opens with a success is skimmed as one - the same shape as 4eff2f4, where a failed
    scheduled item was announced as "Done" before its failure was mentioned. When the checks say there is
    nothing to post, that fact leads and the status word follows it. A healthy pack is untouched: it still
    leads with the status, with its warnings after it."""
    checks = list(checks or [])
    said = [warning_sentence(c, lang, platform) for c in checks]
    nothing = [s for c, s in zip(checks, said) if c.get("kind") == "video"]
    status_word = t(lang, status)
    if not nothing:
        return DOT.join([status_word] + said)
    rest = [s for c, s in zip(checks, said) if c.get("kind") != "video"]
    return DOT.join(nothing + rest + [status_word])
import datetime, time

OUT = os.path.join(config.HOME, "projects")

_POSTERS = {}


def load_bench() -> None:
    """حجز النموذج يُقرأ من الإعدادات: إعادة تشغيل التطبيق لا تنسى أن حد هذا الصوت انتهى اليوم."""
    now = time.time()
    for model, until in (config.load_settings().get("tts_bench") or {}).items():
        try:
            until = float(until)
        except (TypeError, ValueError):
            continue
        if until > now:
            bench(model, until)


def save_bench() -> None:
    cfg = config.load_settings()
    cfg["tts_bench"] = bench_snapshot()
    config.save_settings(cfg)


def poster_src(p) -> str:
    """A frame from the project's video, cached beside it, so the projects list is scannable at a glance.
    Returns a data URI because the list is built the same way on desktop and in the browser."""
    video = getattr(p, "video_path", "") or ""
    if not video or not os.path.exists(video) or not shutil.which("ffmpeg"):
        return ""
    out = naming.poster_file(p, OUT)
    try:
        if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(video):
            with atomic.staging(out) as part:
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", video, "-frames:v", "1",
                                "-vf", "scale=360:-2", part], check=True, timeout=25)
        key = (out, os.path.getmtime(out))
        if key not in _POSTERS:
            import base64
            _POSTERS.clear()
            with open(out, "rb") as f:
                _POSTERS[key] = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
        return _POSTERS[key]
    except Exception:
        return ""


def cover_src(p) -> str:
    """The cover still as a small data URI. Projects made before covers existed get theirs drawn on first view."""
    video = getattr(p, "video_path", "") or ""
    if not video or not os.path.exists(video):
        return ""
    try:
        from ..video.cover import cover_path, render_cover
        cp = cover_path(video)
        if not os.path.exists(cp):
            render_cover(p, cp)
        key = ("cover", cp, os.path.getmtime(cp))
        if key not in _POSTERS:
            import base64, io
            from PIL import Image
            im = Image.open(cp).convert("RGB")
            im.thumbnail((360, 360))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            _POSTERS[key] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        return _POSTERS[key]
    except Exception:
        return ""


# the isolates as well as the marks: the date field carries \u2066..\u2069 so it reads left to right inside
# the Arabic page, and a pasted value must still parse
_BIDI = dict.fromkeys(map(ord, "\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e"
                              "\u2066\u2067\u2068\u2069"), None)

_ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def is_arabic(ch: str) -> bool:
    o = ord(ch)
    return any(lo <= o <= hi for lo, hi in _ARABIC_RANGES)


def text_rtl(text: str, ui_rtl: bool) -> bool:
    """Base direction for a user- or model-authored string: the first letter decides.

    A Latin title inside the Arabic UI then keeps its own order ("5 tips ..." stays
    that way round) while Arabic text is left to read RTL. Digits and punctuation are
    neutral, so "5 نصائح" follows the Arabic letter that comes after them.
    """
    for ch in text or "":
        if ch.isalpha():
            return is_arabic(ch)
    if any(ch.isdigit() for ch in text or ""):
        return False      # dates, times, "9:16": numbers always read left to right
    return bool(ui_rtl)


def isolate(text: str, ui_rtl: bool) -> str:
    """Wrap a string in the bidi isolate matching its own direction.

    Flutter ignores Text.rtl in this Flet version (checked in a browser: "5 tips ..."
    still came out as "tips ... 5" in an RTL page), while Unicode isolates work. So a
    Latin title inside the Arabic UI is wrapped in LRI..PDI and keeps its order, and an
    Arabic string inside an English UI is wrapped in RLI..PDI. Matching strings are left
    untouched, so stored text is never polluted with marks.
    """
    rtl = text_rtl(text, ui_rtl)
    if rtl == bool(ui_rtl):
        return text or ""
    return ("\u2067" if rtl else "\u2066") + (text or "") + "\u2069"


DOT = " ·\u00a0"      # a separator that can only break before itself


def dots(*parts: str) -> str:
    """Join parts with a dot that can only break before it.

    A plain " · " breaks on both sides, and at 360px the break landed after the dot: the project card's
    line ended "Stage: Video ready · en ·", the separator alone, which reads as a typo. A no-break space
    after the dot means a wrapped line ends with its last word and the next one starts "· 16:9".
    """
    return DOT.join(parts)


# Card text: one inner box and one gap, so every card's text sits inside its own border and the space
# between a title and its description is the same everywhere. These two numbers are the only ones; a card
# that wants different spacing is a card that should be using a different shell.
CARD_PAD = 14           # inner padding of every card, on all four sides
CARD_TITLE_GAP = 4      # from a title's last line to its description's first line


def dir_text(text: str, ui_rtl: bool, **kw):
    """ft.Text that keeps the string's own reading order in either UI direction."""
    kw.setdefault("text_align", ft.TextAlign.RIGHT if ui_rtl else ft.TextAlign.LEFT)
    return ft.Text(isolate(text, ui_rtl), rtl=text_rtl(text, ui_rtl), **kw)


def clean_when(text: str) -> str:
    """Strip bidi marks and collapse spaces so a pasted time always parses."""
    return " ".join((text or "").translate(_BIDI).split())


def restore_target(cached, live_max):
    """The offset to restore to: the remembered one, unless the content has grown past it.

    A remembered offset is a stored value and can outlive the content it was measured from - the same
    fault this codebase has been pulling out of its other tools all morning. So it is checked against the
    extent the list reports now: if the content is taller than the number we remembered, a row was added
    while the bar was up and the honest target is the live end, not the stale number. A live extent
    SMALLER than the remembered one is the transient this containment exists for (1369 -> 1319 for one
    relayout pass), not a reason to distrust the number.
    """
    if cached is None:
        return -1
    if live_max is not None and live_max > cached:
        return -1
    return cached


def restore_decision(was_at_end: bool, ms_since_move: float, guard_ms: int) -> str:
    """What one attempt of the end-of-list restore does.

    "stop"    the list was not at its end when the flush happened: leave it alone
    "wait"    a person moved the list inside the guard window: keep hands off for now
    "scroll"  re-assert the end

    The end this restores to is the one the list was at when the flush happened, not the one it reads now.
    Re-reading the live position each attempt looked safer and is the opposite: a flush that clamps the
    offset leaves it below the maximum, so a live read says "not at the end" and the loop stopped without
    ever issuing the scroll, disabling itself in exactly the state it exists to repair. A person who scrolls
    away is held off by the guard instead, which is re-checked on every attempt.
    """
    if not was_at_end:
        return "stop"
    if ms_since_move < guard_ms:
        return "wait"
    return "scroll"


def launcher(page):
    """The Android/iOS opener, scheduled the way this Flet version needs it.

    Page.launch_url is a coroutine here, so handing it to open_path as a plain callable drops it: no
    exception, no launch, and no failure dialog either, because nothing raised. The wrapper below runs
    it on the page's task runner, which is the only way it happens at all.
    """
    def open_url(url):
        page.run_task(page.launch_url, url)
    return open_url


def open_path(path, opener=None):
    """Open a file or folder in the OS default app. Raises FileNotFoundError when it is gone."""
    if not path or not os.path.exists(path):
        raise FileNotFoundError(path)
    if os.name == "nt":
        os.startfile(path)                                   # Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])                     # macOS
    elif os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA"):
        if opener is None:
            raise RuntimeError("no app launcher")
        opener("file://" + path)                             # Android/iOS host app
    else:
        # xdg-open exits non-zero when nothing can open the file; a spawned-and-forgotten
        # process turns that into silence, and silence is the defect this app keeps finding
        try:
            r = subprocess.run(["xdg-open", path], capture_output=True, timeout=15)
        except subprocess.TimeoutExpired:
            return                                           # it is up and running; not our business
        if r.returncode != 0:
            lines = (r.stderr or b"").decode("utf-8", "ignore").strip().splitlines()
            raise RuntimeError(lines[-1] if lines else f"xdg-open exited {r.returncode}")


def project_files(p, out=None):
    """Everything a project owns on disk: json, video, scene audio, export packs."""
    out = out or OUT
    base = naming.stem(p, out)
    paths = [naming.project_file(p, out), naming.video_file(p, out)] + sorted(
        glob.glob(os.path.join(out, f"{base}_scene*.wav")))
    if os.path.isdir(naming.export_dir(p, out)):
        paths.append(naming.export_dir(p, out))
    # Files written before the naming change carry the id instead of the title. Deleting a project has to
    # take them too, or the list keeps a row for a project that is gone.
    legacy = os.path.join(out, p.id)
    paths += [legacy + ".json", legacy + ".mp4"] + sorted(glob.glob(legacy + "_scene*.wav"))
    if os.path.isdir(legacy + "_export"):
        paths.append(legacy + "_export")
    return [x for x in paths if os.path.exists(x)]


def delete_project(p, out=None):
    """Remove a project and its files. Returns (the paths removed, the ones that would not go).

    A file that is open cannot be deleted on Windows: the video may be playing, or the render host may
    hold a scene's wav. Swallowing that told the screen the project was gone when it was not, so every
    failure comes back with the path and the reason for the caller to say."""
    removed, failed = [], []
    for path in project_files(p, out):
        try:
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            removed.append(path)
        except OSError as error:
            failed.append((path, error))
    return removed, failed


def project_still_on_disk(p, out=None):
    """Whether any project file in this folder still carries this project's id.

    The row the user deleted is the one that came from a .json, and after a partial delete it may still
    be there under the title or under the old id. Asking the folder, not the name, is what makes the
    answer true either way."""
    out = out or OUT
    for f in glob.glob(os.path.join(out, "*.json")):
        try:
            with open(f, encoding="utf-8") as fh:
                if json.load(fh).get("id") == getattr(p, "id", ""):
                    return True
        except (OSError, ValueError):
            continue
    return False


def duplicate_project(p, out=None):
    """Copy a project's scenes and settings under a new id, without the rendered files."""
    out = out or OUT
    d = copy.deepcopy(p)
    d.id = uuid.uuid4().hex[:8]
    d.title = f"{p.title or p.idea} (copy)"
    d.video_path = ""
    d.stage = "script" if p.scenes else "new"
    d.save(os.path.join(out, d.id + ".json"))
    return d


def list_projects_with_errors():
    """Projects on disk, and the files that would not load (damaged or half-written)."""
    ok, bad, seen = [], [], set()
    for f in sorted(glob.glob(os.path.join(OUT, "*.json")), key=os.path.getmtime, reverse=True):
        try:
            p = Project.load(f)
        except Exception:
            bad.append(f)
            continue
        if p.id in seen:
            continue          # one project on disk twice, under its old id and its title: newest wins
        seen.add(p.id)
        ok.append(p)
    return ok, bad


def list_projects():
    return list_projects_with_errors()[0]


PAUSES = ["0", "0.5", "1", "2", "3"]


def scroll_later(page, scroller, to_end: bool, delay: float = 0.35) -> bool:
    """Ask a live page to scroll a card into view; a page that has gone away costs only the scroll.

    Measured 2026-12-18: a five-scene run hit the voice quota, the app tried to show its problem card, and the
    card crashed inside page.run_task - "'NoneType' object has no attribute 'loop'" - because the browser had
    been closed. The run stopped, the project sat at stage "script", and the app showed nothing at all. The
    card is the point; scrolling it into view is a nicety, so it is the only thing allowed to fail."""
    if not hasattr(scroller, "scroll_to") or not hasattr(page, "run_task"):
        return False

    async def later():
        await asyncio.sleep(delay)
        try:
            await scroller.scroll_to(offset=-1 if to_end else 0, duration=300)
        except Exception:
            pass

    try:
        page.run_task(later)
        return True
    except Exception:
        return False        # a card that cannot be scrolled is still a card that has to be shown


def main(page: ft.Page):
    st = {"lang": config.load_settings().get("ui_lang", "en"), "view": 0, "current": None, "busy": False}
    st["settings_reset"] = config.take_reset_notice()
    page.title = "GexoCreator"
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0

    def L(k):
        return t(st["lang"], k)

    def fit(w):
        """The one place a control gets a width. A fixed number is a ceiling, never a size: it is
        clamped to what the screen has left after the 24px body padding, so no field can be wider
        than a phone. tests/test_widths.py fails on any literal width over 200 outside this helper."""
        avail = (getattr(page, "width", None) or 0) - 48
        return w if avail <= 0 else max(160, min(w, avail))

    def wide_screen():
        return (getattr(page, "width", None) or 0) >= 700

    def reading_column(content):
        """One content column, centred, at the reading measure.

        760 is roughly the line length a caption should be read at, and every view shares it: a project row
        stretched across 1392px of a desktop window is the same unfinished look the project view had before
        its column was centred.
        """
        return ft.Column([ft.Container(content=content, width=fit(760), expand=True)], spacing=0, expand=True,
                         horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    NAV_H = 80      # the bottom navigation bar: a snackbar that ignores it lands on the icons
    BTN_GAP = 12    # the gap between buttons that belong to one row: one number, so it cannot drift
    SNACK_MAX_W = 560   # a message, not an alert bar: past this a one-line confirmation reads as a stripe
    UNDO_TOP = 56       # the undo bar sits under the app title, over the form, at any scroll position

    SNACK_SECONDS = 4       # how long a confirmation stays up
    SCROLL_GUARD_MS = 350   # how long after the list last moved a restore keeps its hands off
    RESTORE_TRIES = 12      # the relayout never says when it is ready, so the restore is re-issued
    RESTORE_STEP = 0.1      # on a short step; the loop is bounded at the 1.2s the flat sleep cost

    # A workaround, not the design. A flush of the page while a long list is at its end clamps the offset
    # 50px short and nothing puts it back: measured at 1440 on the publish list, 664 -> 614, with a bare
    # page.update() and nothing drawn, so it is not the confirmation bar and not the overlay. An exact
    # itemExtent is not available (the list is a Column with scroll=AUTO, no estimated extent) and a stable
    # key on the scrolling Column was tried and did not help; both are recorded in docs/VERIFICATION.md.
    #
    # NOT REPRODUCED, 10 December 2026, and the sentence above should not be read as established. A bare
    # page.update() with nothing drawn, six seconds after the publish view was built, with the list at 664,
    # sampled at frame rate for 541 frames: the offset did not leave 664 for one frame, and the height and
    # viewport never changed. What does reproduce it is the bar LEAVING the overlay: the frame-rate sampler
    # recorded the content height at 1369, then 1319 for one relayout pass, then 1353, then 1369, with the
    # offset pulled to 614 - 1319 minus the 705 viewport, the new maximum - and held there for 66 to 156ms.
    # Adding the bar is clean. So the removal path re-derives the extent; a flush on its own did not, here,
    # today. The original observation stays as recorded because somebody saw it once.
    #
    # It is scoped to the end of the list on purpose, because that is the only place the clamp was measured:
    # mid-list a flush leaves the offset alone (616 stays 616). So the app remembers whether the list was at
    # its end, and puts it back there; it never writes an offset back over a list the user is part-way down.
    scroll_state = {"pixels": None, "max": None, "moved_at": 0.0, "col": None, "at_end": False,
                    "restore_to": None}

    def on_list_scroll(e):
        """Remember where the list is, whether it is at its end, and when it last moved."""
        px = getattr(e, "pixels", None)
        if px is None:
            return
        top = getattr(e, "max_scroll_extent", None)
        scroll_state["pixels"] = px
        scroll_state["moved_at"] = time.monotonic()
        if top is not None:
            scroll_state["max"] = top
            scroll_state["at_end"] = px >= top - 2

    def keep_scroll_position():
        """Put the list back at its end after a flush, unless it was not there or the user is moving it.

        Yanking somebody's view while their thumb is moving is worse than the jump this is fixing, so any
        scroll inside SCROLL_GUARD_MS drops the restore entirely.

        The target is the offset the list had when it was last at its end, not "the end" read live. That is
        containment, not a cure: it was "the end" because the extent was believed intact, and the frame
        sampler showed it is not. While the bar leaves the overlay the content height drops 1369 -> 1319 for
        one relayout pass, so "the end" is 614 for that pass and the restore lands there. A remembered 664 is
        not a function of the bar at all, which is the property that matters; the relayout still happens and
        the transient still exists. The cause is on the list: the bar's own semantics node is published
        inside the scrolling list's subtree (composition probe, 10 December), so the list's published extent
        moves with the bar. Fixing that means fixing how the overlay is parented, which is the framework's
        side, not this app's.
        """
        col = scroll_state["col"]
        if col is None or not scroll_state["at_end"]:
            return
        target = scroll_state["restore_to"]

        was_at_end = True       # the flush-time read above, not a live one: see restore_decision

        async def later():
            # This used to wait a flat RESTORE_AFTER before restoring, to let the relayout settle. Measured
            # at 1440 on the publish list: the confirmation's text left the screen 4.13s after the press and
            # the offset only landed back at 5.25s, so for 1.12s a person looked at a page 50px short of its
            # end - the strip under the last row, one row still unreachable - and then the list jumped. The
            # relayout does not report when it is ready, so the scroll is re-issued on a short step instead
            # of being held back for the slowest case, and the loop stops the moment it lands.
            for _ in range(RESTORE_TRIES):
                # the guard is re-checked at each attempt, not once when the flush happened: the user has a
                # second of their own in between, and a list they scrolled away from is left alone
                step = restore_decision(was_at_end, (time.monotonic() - scroll_state["moved_at"]) * 1000,
                                        SCROLL_GUARD_MS)
                if step == "stop":
                    return
                # The guard above only covers a scroll in the last SCROLL_GUARD_MS, and the loop can run
                # twelve steps over 1.2s: a person who scrolled away 400ms ago would be yanked back to a
                # remembered offset by a restore that has outlived the moment it was issued for. Measured
                # on the publish list: scrolled to 0 while the bar was up, left at 664 when it went. The
                # list says whether it is still at its end, so the restore stops the moment it is not.
                if not scroll_state["at_end"]:
                    return
                if step == "scroll":
                    try:
                        # an absolute offset, not -1: -1 is measured from an extent that is briefly wrong
                        await col.scroll_to(offset=restore_target(target, scroll_state["max"]))
                    except Exception:
                        pass        # too early in the relayout: the next step tries again
                await asyncio.sleep(RESTORE_STEP)

        try:
            page.run_task(later)
        except Exception:
            pass

    def snack(msg):
        """A confirmation painted over the page, not laid out in it, and not a dialog.

        It used to be a SnackBar shown through page.show_dialog, which is a dialog route: while it was up the
        page was frozen. Measured at 1440 with the bar up, a click on the Settings tab did not navigate and
        four wheel events left the scroll offset at 664. A message that stops the user's taps landing and
        their list scrolling is worse than one that moves the list, so the bar is a container in
        page.overlay: it takes no layout space and blocks nothing outside its own rectangle.

        The lift above the navigation bar is the container's bottom inset, and the cap is its side insets: at
        1440 that is (1440 - 560) / 2, so the bar is 560 wide and centred; at a phone width the insets stay
        12 and the bar is the window minus 24, as before. on_click is what makes the bar absorb a tap rather
        than let it through to whatever is underneath it.
        """
        page_w = getattr(page, "width", None) or 0
        inset = 12 if page_w <= SNACK_MAX_W + 24 else (page_w - SNACK_MAX_W) / 2
        bar = ft.Container(
            content=ft.Text(msg, size=14, color=ft.Colors.ON_INVERSE_SURFACE),
            bgcolor=ft.Colors.INVERSE_SURFACE,
            padding=ft.Padding(16, 12, 16, 12),
            border_radius=4,
            left=inset, right=inset, bottom=NAV_H,
            on_click=lambda e: None,
        )
        # remember where the list was before the bar exists: the restore aims there, not at an end that the
        # removal path moves underneath it
        scroll_state["restore_to"] = scroll_state["max"] if scroll_state["at_end"] else None
        page.overlay.append(bar)
        page.update()
        keep_scroll_position()      # this flush clamps the list too, if it is at its end

        def drop():
            try:
                if bar in page.overlay:
                    page.overlay.remove(bar)
                    page.update()
                    keep_scroll_position()
            except Exception:
                pass

        timer = getattr(threading, "Timer", None)
        if timer:
            timer(SNACK_SECONDS, drop).start()

    clip = None
    try:                       # Flet 1.1.4 has no page.set_clipboard; the clipboard is a service
        clip = ft.Clipboard()
        page.services.append(clip)
    except Exception:
        clip = None

    def copy_path(e, text=None, said=None):
        """Put the path on the clipboard, and say so in the dialog itself.

        Clipboard.set is a coroutine in this Flet version, so calling it does nothing at all - the same
        trap as scroll_to. And a snackbar raised here sits behind the modal dialog, so the confirmation
        goes in the dialog, next to the button that caused it.
        """
        if clip is None:
            return
        try:
            page.run_task(clip.set, text or "")
        except Exception:
            return
        if said is not None:
            said.value = L("copied")
            said.update()

    def open_target(path, folder=False, missing_key="no_video"):
        target = os.path.dirname(path) if folder else path
        try:
            open_path(target, opener=launcher(page) if hasattr(page, "launch_url") else None)
        except FileNotFoundError:
            snack(L(missing_key))
        except Exception as ex:
            # say it in the app, with the path, so the file is still reachable when the opener fails
            said = ft.Text("", size=12, color=ft.Colors.GREEN_300)
            page.show_dialog(ft.AlertDialog(
                title=ft.Text(L("open_failed")),
                # Selectable text never reached the semantics tree, so the one thing this dialog exists to
                # hand over was invisible to a screen reader and unreadable by a test. ft.Semantics around it
                # did not surface either (tried with and without container). So the path is ordinary text -
                # readable and announced - and the copy is a button: one tap, labelled, and testable. Dragging
                # a selection across a path on a 360 screen was the alternative, and it is the worse one.
                content=ft.Column([ft.Text(L("open_failed_help"), size=13),
                                   ft.Text(str(target), size=12), said],
                                  spacing=8, tight=True),
                actions=[ft.TextButton(L("copy_path"), on_click=lambda e, t=str(target): copy_path(e, t, said)),
                         ft.FilledButton(L("close"), on_click=lambda e: page.pop_dialog())]))

    # ---------- views
    def scheduled_section():
        """Pending posts the background poller will publish, with a way to cancel one."""
        queued = scheduler.load()
        items = [i for i in queued if i.get("status") == "pending"]
        # a failure stays here until the user dismisses it: announced once by the ticker and then gone is half
        # a fix, because he reads it while doing something else and comes back to a section that looks clean
        failed = [i for i in queued if i.get("status") == "failed"]
        # a missed item stays on the screen for the same reason a failed one does: the app decided not to post
        # it, and a row that vanishes leaves him to work out whether it went out
        missed = [i for i in queued if i.get("status") == "missed"]
        # an uncertain row is the one that most needs him: the app wrote down that it was about to post and never
        # wrote down what happened, so only he can look at the account. A row that vanished would leave the one
        # question he has to answer unanswered on the screen.
        uncertain = [i for i in queued if i.get("status") == "uncertain"]
        # An exported row stays for the reason a missed one does, and it used to be the one outcome that
        # vanished: the post did not go out, a pack is sitting in his folder to post by hand, and the ticker
        # says so once in four seconds. The queue then looked clean, and a clean queue reads as "nothing
        # waiting for me". Measured 2026-12-17: an exported row rendered nowhere on the screen at all.
        exported = [i for i in queued if i.get("status") == "exported"]
        # A queue file the app could not read is said out loud, once, above whatever else the section holds: an
        # empty section reads as "nothing scheduled", and he would never know the file was there and broken.
        broken = scheduler.unreadable()
        broken_row = ([ft.ListTile(leading=ft.Icon(ft.Icons.WARNING_AMBER),
                                   title=dir_text(L("queue_unreadable").format(
                                       name=os.path.basename(broken)), is_rtl(st["lang"])))]
                      if broken else [])
        if not items and not failed and not missed and not uncertain and not exported:
            return ft.Column(broken_row, spacing=0, tight=True) if broken_row else ft.Container()
        rows = []
        for it in items + failed + missed + uncertain + exported:
            is_failed = it.get("status") == "failed"
            is_exported = it.get("status") == "exported"
            is_missed = it.get("status") == "missed"
            is_uncertain = it.get("status") == "uncertain"
            pid = it.get("platform", "")
            name = platform_name(st["lang"], pid)
            title = it.get("title") or ""
            if not title:
                try:
                    title = Project.load(it["project"]).title
                except Exception:
                    title = os.path.basename(it.get("project", "")).rsplit(".", 1)[0]
            try:
                when = datetime.datetime.fromisoformat(it["when"]).strftime("%Y-%m-%d %H:%M")
            except Exception:
                when = it.get("when", "")
            done_row = it.get("status") != "pending"     # fired, missed, failed or uncertain: nothing left to cancel
            def cancel(e, iid=it.get("id"), done=done_row):
                scheduler.remove(iid); render()
                # dismissing a row that already happened takes the row away and nothing else: the pack is still
                # in his folder and the record still says the post did not go out. "Canceled" was a lie about
                # the past, and a bare "Done" would have been a lie about what the press did.
                snack(L("canceled" if not done else "row_dismissed"))
            ui_rtl = is_rtl(st["lang"])
            # the date and what will happen are two Texts: one line holding both would put the date's
            # isolates around the words as well. The kind is read from the account as it is now, not from the
            # promise made when he pressed Schedule: the row is read at a moment, and if he links the account
            # before the time comes the post goes out, so a row still saying "reminder" would be promising an
            # export that will not happen.
            # a failed row carries the failure and nothing else on that line: the date it was due has passed,
            # and beside the sentence it squeezed to a single character at 360px
            kind_row = (ft.Row([dir_text(L("schedule_failed"), ui_rtl)], spacing=6, tight=True) if is_failed
                        else ft.Row([dir_text(L("post_missed"), ui_rtl)], spacing=6, tight=True) if is_missed
                        else ft.Row([dir_text(L("post_uncertain"), ui_rtl)], spacing=6, tight=True) if is_uncertain
                        else ft.Row([dir_text(L("reminded"), ui_rtl)], spacing=6, tight=True) if is_exported
                        else ft.Row([dir_text(when, ui_rtl), ft.Text("·"),
                                     dir_text(L("kind_post" if manager.will_post(pid) else "kind_remind_row"),
                                              ui_rtl)], spacing=6, tight=True))
            # وعدٌ تغيّر: جدوله منشوراً والحساب مرتبط، ثم انقطع الربط قبل الموعد. السطر يقول ما سيحدث
            # الآن («تذكير»)، وهذا صحيح عن المستقبل وصامت عن التغيير - هو وعد بمنشور صار أصغر ولا يعرف.
            # فيُقال التغيير وسببه وطريقه، ويبقى "post" في الملف سجلاً لما طلبه هو.
            # Which sentence depends on WHY it will not post. A refusal is the one case he can act on -
            # relink - and telling him the account is "not linked" sends him looking for an account that is
            # sitting right there. Measured 2026-12-17: a refused token rendered the not-linked sentence.
            note_key = "promise_refused" if manager.link_state(pid) == "refused" else "promise_changed"
            promise_note = (dir_text(L(note_key), ui_rtl, size=12)
                            if (it.get("promised") == "post" and not manager.will_post(pid)) else None)
            if wide_screen():
                head = ft.Row([dir_text(title, ui_rtl), ft.Text("·"), dir_text(name, ui_rtl)], spacing=6, tight=True)
                sub = ft.Column([kind_row, promise_note], spacing=0, tight=True) if promise_note else kind_row
            else:
                # a phone row has about 209px of text between its two icons, and that holds one fact per
                # line. Project and platform on one line put the title under the cancel button at 360px, so
                # on a phone the project takes the first line and the platform the second.
                head = dir_text(title, ui_rtl, no_wrap=True, max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS)
                sub = ft.Column([dir_text(name, ui_rtl, no_wrap=True, max_lines=1,
                                          overflow=ft.TextOverflow.ELLIPSIS), kind_row]
                                + ([promise_note] if promise_note else []), spacing=0, tight=True)
            # the control that takes back a commitment names the commitment. Two queue rows both read
            # "Cancel, <project>, <platform>, <time>" because the button's word merged into the row and the
            # button itself had no name, so nothing on the screen or in a screen reader said which post a
            # press would cancel - and the app answers "Canceled" whichever one it was.
            rows.append(ft.ListTile(title=head, subtitle=sub,
                                    leading=ft.Icon(ft.Icons.ERROR_OUTLINE if is_failed else ft.Icons.SCHEDULE),
                                    content_padding=ft.Padding(left=0 if ui_rtl else 16, top=0,
                                                               right=16 if ui_rtl else 0, bottom=0),
                                    trailing=ft.Semantics(container=True, button=True, exclude_semantics=True,
                                                          # a row that has already happened is not a
                                                          # commitment to take back: pressing the same control
                                                          # answers "Canceled" for a post that went out or a
                                                          # pack that is waiting in his folder. Measured
                                                          # 2026-12-17: an exported row offered "Cancel the post
                                                          # for X", and the app would have said Canceled for a
                                                          # post that already fired. It dismisses the row now.
                                                          label=L("dismiss_named" if done_row else "cancel_named").format(name=title),
                                                          content=ft.IconButton(ft.Icons.CLOSE,
                                                                                tooltip=L("dismiss" if done_row else "cancel"),
                                                                                width=48, height=48, on_click=cancel))))
        # the number counts the rows the section shows, not one kind of row in it: a header reading
        # "Scheduled · 0" above a section holding one failed row is a number bound to a different quantity
        # than the one its label names
        return ft.Column(broken_row
                         + [ft.Text(dots(L("scheduled_queue"), str(len(rows))), weight=ft.FontWeight.BOLD)] + rows,
                         spacing=0, tight=True)

    def projects_view():
        ps, bad = list_projects_with_errors()
        queue = scheduled_section()
        if not ps and not bad:
            return reading_column(ft.Column([queue, ft.Text(L("no_projects"), size=18)],
                                            alignment=ft.MainAxisAlignment.CENTER, expand=True))
        def ask_delete(p):
            def yes(ev):
                page.pop_dialog()
                _removed, failed = delete_project(p, OUT)
                gone = not project_still_on_disk(p, OUT)
                if gone and st["current"] is not None and st["current"].id == p.id:
                    st["current"] = None
                render()
                if not gone:
                    snack(L("delete_failed"))
                elif failed:
                    snack(L("deleted_partly").format(n=len(failed)))
                else:
                    snack(L("deleted"))
            page.show_dialog(ft.AlertDialog(
                title=ft.Text(L("delete")), content=ft.Text(L("delete_confirm")),
                actions=[ft.TextButton(L("cancel"), on_click=lambda ev: page.pop_dialog()),
                         ft.FilledButton(L("delete"), on_click=yes)]))

        rows = []
        for p in ps:
            def open_p(e, p=p):
                st["current"] = p; st["view"] = 2; render()
            def open_dir(e, p=p):
                open_target(naming.project_file(p, OUT), folder=True, missing_key="open_failed")
            def dup(e, p=p):
                try:
                    duplicate_project(p, OUT)
                except OSError as ex:
                    snack(friendly(ex, st["lang"])); return
                render(); snack(L("duplicated"))
            def rm(e, p=p):
                ask_delete(p)
            ui_rtl = is_rtl(st["lang"])
            # the menu button is a thumb target on the row a thumb lands on most, so it is 48x48 and its box
            # runs to the row's own edge. Left at Flutter's 40px icon button, its box stopped 24px short of
            # the edge and a press in that strip opened the project: a near miss landing on a different
            # action. The trailing content padding is given up on that side (and on the leading side in
            # Arabic) so there is no strip left that belongs to the row instead of the button.
            menu = ft.PopupMenuButton(
                content=ft.Icon(ft.Icons.MORE_VERT), tooltip=L("more"), width=48, height=48, items=[
                    ft.PopupMenuItem(content=ft.Text(L("open_folder")), icon=ft.Icons.FOLDER_OPEN, on_click=open_dir),
                    ft.PopupMenuItem(content=ft.Text(L("duplicate")), icon=ft.Icons.CONTENT_COPY, on_click=dup),
                    ft.PopupMenuItem(content=ft.Text(L("delete")), icon=ft.Icons.DELETE_OUTLINE, on_click=rm)])
            shot = poster_src(p)
            # one line, always. ListTile switches to its three-line layout when a title wraps, and that
            # layout is taller and spaces the subtitle further from the title, so a list of projects read
            # as rows of two different sizes (64 px and 108 px at 430 wide, pitch 18 against 26). The row
            # is scanned, so it keeps one size; the whole title is one tap away on the detail screen.
            rows.append(ft.ListTile(title=dir_text(p.title or p.idea, ui_rtl, max_lines=1,
                                                  overflow=ft.TextOverflow.ELLIPSIS),
                                    # no "Stage:" label: with it the line was 240px against the card's 180,
                                    # so it wrapped and the separator was left alone at the end of the line.
                                    # The value says what it is ("Video ready"), and without the label the
                                    # whole line fits on one line at 360.
                                    subtitle=ft.Text(dots(L("stage_" + p.stage_claim()),
                                                          isolate(dots(p.lang, p.aspect), ui_rtl))
                                                     + (DOT + L("stand_in_badge") if p.backend == "stand-in" else "")),
                                    leading=(ft.Image(src=shot, width=76, height=44, fit=ft.BoxFit.COVER,
                                                      border_radius=6, error_content=ft.Icon(ft.Icons.MOVIE))
                                             if shot else ft.Icon(ft.Icons.MOVIE)),
                                    content_padding=ft.Padding(left=0 if ui_rtl else 16, top=0,
                                                               right=16 if ui_rtl else 0, bottom=0),
                                    trailing=menu, on_click=open_p))
        for f in bad:
            def drop(e, f=f):
                # This row is the only way out of a file that cannot be opened, so a removal that fails must
                # not say "deleted": it said so either way, and on a read-only folder the file stayed and the
                # row came back on the next render with nothing explaining why he still has it.
                try:
                    os.remove(f)
                except OSError as ex:
                    render(); snack(L("broken_not_deleted").format(reason=ex.strerror or str(ex))); return
                render(); snack(L("deleted"))
            # the app names files from the project's title, so a long title means a long file name, and a
            # 52-character name at 360 wrapped to three lines and pushed the row to four. Shortened in the
            # middle, which still says which file it is: the start and the end both survive.
            name = os.path.basename(f)
            short = name if len(name) <= 30 else name[:18] + "\u2026" + name[-11:]
            # the hint gets its own line. On one line with the name, at 360px in Arabic, the shortened name
            # broke after its ellipsis and the hint landed between the two halves, so the row read
            # "a-save-that-stoppe..." then the hint then "scenes.json" at the far edge. A bidi isolate around
            # the name changed the render by nothing, so the fix is to stop the name sharing a line.
            # the same two faults the projects row had: the button's tooltip merged up into the row, which
            # then read "Delete, Unreadable project, half-written.json", and the button itself was an
            # unnamed 40x40 box. On the one row whose only action deletes a file, the control is named and
            # is a 48px target that reaches the row's edge.
            rows.append(ft.ListTile(title=ft.Text(L("broken_project")),
                                    subtitle=ft.Text(short + "\n" + L("broken_hint")),
                                    leading=ft.Icon(ft.Icons.WARNING_AMBER),
                                    content_padding=ft.Padding(left=0 if ui_rtl else 16, top=0,
                                                               right=16 if ui_rtl else 0, bottom=0),
                                    # exclude_semantics keeps the name single: with the tooltip also in the
                                    # tree the node read "Delete\nDelete". The tooltip stays for the mouse
                                    # and for the unit test that finds this control by it.
                                    trailing=ft.Semantics(container=True, button=True, label=L("delete"),
                                                          exclude_semantics=True,
                                                          content=ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                                                                tooltip=L("delete"), width=48,
                                                                                height=48, on_click=drop))))
        return reading_column(ft.Column([queue, ft.ListView(rows, expand=True)], spacing=6, expand=True))

    def _hide_then(widget):
        """Take a card off the screen before the action it belongs to runs.

        The card describes the state before the press, so keeping it after the press says the press did
        not register - and its button stays live over work it already started."""
        widget.visible = False
        page.update()

    def run_project(p, bar=None, status=None, n_scenes=None, fb=None):
        """Run a project from the stage it reached. Finished scenes are on disk and in the voice
        cache, so a retry after a failure or a restart continues instead of starting over."""
        names = {"script": "step_script", "voice": "step_voice", "video": "step_video"}
        order = ["script", "voice", "video"]
        st.pop("render_problem", None)
        if bar is not None:
            bar.visible = True; bar.value = 0
        if status is not None:
            status.value = L("step_script")
        page.update()

        def notice(model, reason, nxt):
            """Says a model was swapped while it is happening: which one, why, and what is being tried.
            The line stays in st so the finished screen can still say it. A fallback the user only learns
            about afterwards is the silence that made "why did my script come from 3.6" unanswerable."""
            # مراجعة اللغة ليست تبديل موديل: لا "من → إلى" فيها، والجملة تقول ما حدث للنص
            if reason in ("proof_failed", "proof_numbers"):
                # مراجعة اللغة ليست تبديل موديل، والجملة تقول ما حدث للنص ولماذا رُفض التصحيح
                text = L(reason)
            else:
                text = fallback_notice(model, reason, nxt, st.get("lang", "en"))
            st["fallback_notice"] = text
            # Its own line, not the status line: the very next progress tick rewrites that one, so a
            # notice written there was on screen for milliseconds and the frame test could not find it.
            if fb is not None:
                lines = text.split("\n")
                # fb هي لافتة الحاوية الآن، والنصان داخل العمود الذي تلفّه
                inner = getattr(fb, "content", fb)
                if hasattr(inner, "controls") and inner.controls:
                    tail = inner.controls[-1]
                    if hasattr(tail, "controls"):
                        inner = tail
                try:
                    inner.controls[0].value = lines[0]
                    inner.controls[1].value = lines[1] if len(lines) > 1 else ""
                except (IndexError, AttributeError):
                    pass
                inner.visible = True
                fb.visible = True
                try:
                    fb.update()
                except Exception:
                    pass
            page.update()

        def work():
            from ..server.client import RemoteInterrupted

            def prog(step, f):
                label = L("queued") if step == "queued" else L(names.get(step, "step_script"))
                # f is None for a stage that cannot measure itself - the script is one request, so a
                # percentage there could only ever read 0 and sit there for the whole wait (measured
                # 2026-12-17: "Writing script 0% - 0% of the work" at forty seconds, model already swapped
                # twice underneath). A stage that cannot measure itself says what it is doing and no number.
                measured = 0 if f is None else f
                overall = (order.index(step) + measured) / 3 if step in order else 0
                if status is not None:
                    if step == "queued" or f is None:
                        status.value = label
                    else:
                        # Two numbers on one visual read as one fact, so both are said: the stage's own
                        # percentage and the whole run's. The bar is the second one.
                        status.value = dots(f"{label} {int(f * 100)}%", f"{int(overall * 100)}% {L('of_work')}")
                if bar is not None:
                    bar.value = (order.index(step) + measured) / 3 if step in order else 0
                page.update()
            try:
                # A run that is going says so on the project, so a person who closes the tab and comes back
                # reads "a run is going since HH:MM" instead of a half-written script with no explanation.
                # The mark is set here and written by the run's own saves: an extra save of its own moved the
                # host re-render's project file (tests/test_ui.py::test_publish_rerender_on_host_keeps_one_project
                # went red on it), and the first stage save is a moment later anyway.
                p.running_since = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                host = config.load_settings().get("host_url", "").strip()
                demo = bool(st.get("demo", not config.get_secret("gemini_key")))
                n = n_scenes if n_scenes is not None else max(len(p.scenes), 5)
                # تشغيل بصوت مثبَّت انتهى حده اليوم لا يبدأ: كل سطر سيُرفض، والرفض نفسه قال متى يعود.
                # الصوت غير المثبَّت لا يُحجز هنا، لأن المشي يجرّب صوتاً آخر بنفسه.
                load_bench()
                if not demo and p.voice_model and spent_until(p.voice_model) > 0:
                    raise SpentVoice(f"spent voice: {p.voice_model}", model=p.voice_model,
                                     retry_after=spent_until(p.voice_model))
                if host and p.stage == "new":
                    from ..server.client import render_remote
                    os.makedirs(OUT, exist_ok=True)
                    mp4, js = naming.video_file(p, OUT), naming.project_file(p, OUT)
                    render_remote(host, p.idea, mp4, config.get_secret("host_token") or None, p.lang, p.aspect,
                                  scenes=n, demo=demo, progress=prog, project_out=js)
                    done_p = Project.load(js); done_p.video_path = mp4
                    # The host answers with its own project: it is the same project re-rendered, so it keeps
                    # the id it had here, and the file follows whatever title came back.
                    done_p.id = p.id
                    saved_as = naming.save_project(done_p, OUT)
                    if os.path.abspath(js) != os.path.abspath(saved_as) and os.path.exists(js):
                        os.remove(js)      # the file the host wrote is replaced by the one named for its title
                else:
                    run_all(p, OUT, demo, prog, n, on_fallback=notice); done_p = p
                # Cleared in memory only: a finished project is stage "video", and progress_sentences says
                # nothing for that stage, so an extra save here would only move files the host path already
                # wrote (tests/test_ui.py::test_publish_rerender_on_host_keeps_one_project).
                done_p.running_since = ""
                st.pop("render_problem", None)
                st["current"] = done_p; st["view"] = 2
            except RemoteInterrupted:
                st["render_problem"] = {"kind": "interrupted", "text": L("interrupted"), "project": p}
            except Exception as ex:
                # A spent daily allowance on a pinned voice is a choice, not just a wall: wait it out, or
                # switch the whole project to the other model and re-record every line in one voice. The
                # offer carries what the switch costs in requests, so it cannot be a second wall in
                # disguise. Each model's cap is remembered from its own refusal - no published page has it.
                caps = dict(config.load_settings().get("tts_caps") or {})
                if getattr(ex, "limit", None) and getattr(ex, "model", ""):
                    caps[ex.model] = ex.limit
                    cfg = config.load_settings()
                    cfg["tts_caps"] = caps
                    config.save_settings(cfg)
                if isinstance(ex, QuotaError) and ex.per_day and getattr(ex, "model", ""):
                    # الرفض اليومي يقول متى يعود: يُحفظ، فإعادة التشغيل لا تعيد استهلاك طلب لتعلّم ذلك
                    bench(ex.model, time.time() + (ex.retry_after or 86400))
                    save_bench()
                avail = config.load_settings().get("text_ok") or None
                toffer = text_switch_offer(ex, caps, st["lang"], lines_now=len(p.scenes or []),
                                          available=avail)
                # The cause is kept on the project, not only in a card that a closed tab can swallow: a
                # person who opens this tomorrow reads why it stopped, and what to do then.
                try:
                    p.running_since = ""      # the run is not going any more: the stopped reason takes over
                    stopped.record_stop(p, ex, st["lang"])
                    naming.save_project(p, OUT)
                except Exception:
                    pass        # a project that cannot be saved still shows its card
                st["render_problem"] = {"kind": "error", "text": friendly(ex, st["lang"]), "project": p,
                                        # صوت انتهى حده اليوم لا يُعاد أيضاً: الحارس يرفض قبل أي طلب،
                                        # فالزر يعيد البطاقة نفسها ولا يفعل شيئاً
                                        "no_retry": classify(ex) in ("model_gone", "spent_voice"),
                                        "offer": switch_offer(ex, p.scenes, getattr(p, "voice_model", ""),
                                                              caps, st["lang"],
                                                              spent={m for m, until in
                                                                     (config.load_settings().get("tts_bench") or {}).items()
                                                                     if until > time.time()}),
                                        # نصٌّ منتهٍ: موديل نص آخر يعني سيناريو جديداً، فكل سطر يُسجَّل
                                        # من جديد أيضاً. الثمن يُحسب بعدد السطور القائمة، لا يُفترض.
                                        "text_offer": toffer,
                                        # وبلا بديل لا زر ولا سطر تحويل: البطاقة نفسها تقول أين يُختار
                                        # غيره ومتى تعود حصته، لأن زر الإعدادات عليها أُزيل.
                                        "text_dead_end": "" if toffer else text_dead_end(ex, st["lang"], avail)}
            render()
        threading.Thread(target=work, daemon=True).start()

    def switch_voice(problem, bar=None, status=None, n_scenes=None, fb=None):
        """A deliberate switch of the whole project to the other voice model, then a fresh run.

        The project's pinned model changes, so the voice cache - keyed on the model that spoke - cannot
        replay the old narrator, and every line is re-recorded in one voice."""
        p = problem.get("project")
        offer = problem.get("offer") or {}
        if p is None or not offer.get("model"):
            return
        was = p.voice_model
        p.voice_model = offer["model"]
        # The card offers this switch as the way out of a spent allowance, so a write that fails must not
        # leave the button doing nothing: it raised out of the click handler, no sentence appeared, and the
        # file still named the spent model, so the next launch offered the same switch again.
        try:
            naming.save_project(p, OUT)
        except OSError:
            p.voice_model = was
            snack(L("switch_not_saved")); return
        st["current"] = p
        run_project(p, bar, status, n_scenes, fb)

    def switch_text(problem, bar=None, status=None, n_scenes=None, fb=None):
        """موديل نص آخر: تحويل لا إعادة محاولة. السيناريو يُكتب من جديد، والمرحلة تعود إلى البداية، وكل
        سطر يُسجَّل بصوت جديد لأن مفتاح الذاكرة الصوتية هو نص السطر نفسه."""
        p = problem.get("project")
        offer = problem.get("text_offer") or {}
        if p is None or not offer.get("model"):
            return
        was, was_stage = p.text_model, p.stage
        p.text_model = offer["model"]
        p.stage = "new"          # بلا هذا يُعاد استخدام السيناريو القديم ولا يُكتب شيء من جديد
        try:
            naming.save_project(p, OUT)
        except OSError:
            p.text_model, p.stage = was, was_stage
            snack(L("switch_not_saved")); return
        st["current"] = p
        run_project(p, bar, status, n_scenes, fb)

    def problem_card(problem, retry, switch=None, text_switch=None):
        """The failure in plain words, with a way out. Retry resumes that same project: the scenes
        it already voiced come back from the cache instead of being recorded again."""
        proj = problem.get("project")
        rows = [dir_text(problem.get("text", ""), is_rtl(st["lang"]), size=14)]
        offer = problem.get("offer") or {}
        gone = bool(problem.get("no_retry"))
        # لا Retry على بطاقة نموذج مسحوب: إعادة المحاولة تُعيد تثبيت الصوت المسجَّل وتعود بنفس 404،
        # فقيس ذلك مرتين فأخفق مرتين. والزر يُرفع لا يُعطَّل، لأن زراً معطلاً يقول إن الشيء قابل للإعادة.
        # ولا زر إعدادات على البطاقة: يفتح نفس شاشة الإعدادات التي يفتحها الشريط في الأسفل، فلا سياق
        # معه - باب ثانٍ إلى نفس الغرفة ليس مخرجاً. وحين لا بديل يبقى السطر هو ما يقول أين يُختار غيره.
        # كل زر على البطاقة يُخفيها قبل أن يعمل: البطاقة تصف الحالة التي قبل الضغط، وبقاؤها بعده يقول
        # إن الضغط لم يُسجَّل. قيس ذلك على شاشة 360 (2026-12-14، /downloads/card_after_switch_360.png):
        # بعد "Switch voice model" كان المشروع على الصوت الآخر والتشغيل جارياً، والبطاقة ما زالت تقول
        # "This voice has no requests left today" وتعرض التحويل نفسه وزرّه حياً فوق تشغيل جارٍ.
        holder = {}

        def act(fn):
            def go(e):
                card = holder.get("card")
                if card is not None:
                    card.visible = False
                    page.update()
                fn()
            return go

        buttons = []
        if not gone:
            buttons.append(ft.FilledButton(L("retry"), icon=ft.Icons.REFRESH, on_click=act(lambda: retry(problem))))
        if offer:
            # the cost of the switch sits above its button, so the number is read before the tap. One short
            # line each, because a long sentence wraps and can leave one word alone on its last line.
            rows += [dir_text(line, is_rtl(st["lang"]), size=13) for line in offer.get("lines", [])]
            # لا زر حين لا يتسع البديل لسطور المشروع: زر يفشل في المنتصف يترك المشروع بصوتين.
            if switch is not None and offer.get("button"):
                # على بطاقة النموذج المسحوب التحويل هو أول زر: هو الوحيد الذي يحلّ الحالة.
                buttons.insert(0 if gone else 1, ft.OutlinedButton(offer["button"], icon=ft.Icons.SWAP_HORIZ,
                                                                  on_click=act(lambda: switch(problem))))
        toffer = problem.get("text_offer") or {}
        if toffer:
            # سطور العرض، وآخرها سطر العاقبة: "يُكتب السيناريو من جديد" يجلس مباشرة فوق صف الأزرار،
            # فالزر نفسه يمكن أن يبقى قصيراً ("تحويل موديل النص") بلا أن يفقد المعنى.
            rows += [dir_text(line, is_rtl(st["lang"]), size=13) for line in toffer.get("lines", [])]
            if text_switch is not None and toffer.get("button"):
                buttons.insert(0 if gone else 1, ft.OutlinedButton(toffer["button"], icon=ft.Icons.EDIT_NOTE,
                                                                  on_click=act(lambda: text_switch(problem))))
        dead = problem.get("text_dead_end") or ""
        if dead:
            # آخر سطر في البطاقة: أين يُختار موديل آخر، ومتى تعود الحصة. البطاقة قد لا تحمل زراً ينجح،
            # فلا يجوز أن تُقرأ كأن التطبيق توقف عن المحاولة.
            rows.append(dir_text(dead, is_rtl(st["lang"]), size=13))
        if buttons:
            rows.append(ft.Row(buttons, spacing=8, wrap=True))
        holder["card"] = ft.Container(content=ft.Column(rows, spacing=6), padding=CARD_PAD, border_radius=10,
                                     bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.AMBER))
        return holder["card"]

    def show_problem_card(scroller, to_end: bool):
        """بطاقة الفشل تحمل فعلها الوحيد في آخرها، ووضع البطاقة في الشاشة لا يكفي: الزر نفسه يجب أن يكون
        داخلها، وإلا صار الفشل انحشاراً على بُعد تمريرة واحدة. عمود النموذج الجديد بطاقته آخر عناصره،
        فالنهاية هي موضعه؛ وعمود المشروع بطاقته بعد العنوان، فأوله هو موضعه. والتمرير مهمة لا سطر، لأن
        scroll_to بعد update مباشرة يُسقَط."""
        scroll_later(page, scroller, to_end)

    def named(control, label, shown, text=None):
        """A dropdown Flet puts no semantics node on is unreachable for a screen reader and unpressable for
        a test: the form had seven of them. The wrapper is the node. The accessible name is the label, so
        the value goes into the label and is kept current: `value` is a separate semantics property and
        never reached aria-label, which is why the first attempt announced the opening value forever."""
        box = ft.Semantics(label=f"{label} {shown}", content=control)

        def follow(e):
            value = getattr(e.control, "value", None)
            if value is None:
                value = getattr(e, "data", "")
            box.label = f"{label} {text(value) if text else value}"
            try:
                box.update()
            except Exception:
                pass
        # Flet 1.1.4's Dropdown has no on_change at all: its event is on_select. Assigning on_change built
        # a plain attribute that nothing ever called, so the first two attempts announced the value the
        # form opened with forever - confidently wrong, which is worse than saying nothing.
        if hasattr(control, "on_select"):
            control.on_select = follow
        else:
            control.on_change = follow
        return box

    def new_view():
        # One number for the width of everything in this form: the idea box, the two-column rows and the
        # progress bar. The idea box used to take its own intrinsic width and the bar had none, so the bar
        # ran 461px wider than the fields it reports on and every element had its own right edge.
        idea = ft.TextField(label=L("idea"), multiline=True, min_lines=2, max_lines=4,
                            value=st.get("host_idea", ""), hint_text=L("idea_example"))
        # Flet paints a field's floating label onto its canvas and exposes no semantics node for it, so a
        # screen reader reads the box as unlabelled - the same reason the caption and "when" fields are
        # wrapped. Measured 2026-12-17: the form exposed zero textboxes to the tree while the DOM had this one
        # at 24,81 386x78, so the field that starts every run was the one field a screen reader could not find.
        idea_box = ft.Semantics(label=L("idea"), textfield=True, content=idea)
        # one line under the box, always the same line: what to type, or why nothing happened
        idea_note = ft.Text(L("idea_hint"), size=12, color=ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE))
        def pair_w():
            """Two controls to a row on a phone, one row each on a desktop."""
            avail = (getattr(page, "width", None) or 0) - 48
            if avail <= 0 or avail >= 480:
                return 200
            return max(150, (avail - 12) // 2)
        w2 = pair_w()
        form_w = fit(2 * w2 + 10)     # both columns plus the row spacing: the form's own width
        idea.width = form_w
        lang = ft.Dropdown(label=L("language"), value="en" if st["lang"] == "en" else "ar", width=w2,
                           options=[ft.DropdownOption("en", "English"), ft.DropdownOption("ar", "العربية")])
        aspect = ft.Dropdown(label=L("aspect"), value="16:9", width=w2, options=[ft.DropdownOption(a) for a in ("16:9", "9:16", "1:1", "4:5", "2:3")])
        lang_box = named(lang, L("language"), "English", lambda v: {"en": "English", "ar": "العربية"}.get(v, v))
        aspect_box = named(aspect, L("aspect"), aspect.value)
        # the longest label ("Informative") is clipped by a half-width box, so on a phone this one
        # spans both columns instead of ending at an x that lines up with nothing
        tone = ft.Dropdown(label=L("tone"), value="informative", width=fit(2 * w2 + 10) if w2 < 200 else w2,   # 10 is the row spacing: both columns exactly
                           options=[ft.DropdownOption(k, L("tone_" + k)) for k in ("informative", "energetic", "friendly", "serious")])
        tone_box = named(tone, L("tone"), L("tone_" + tone.value), lambda v: L("tone_" + v))
        music = ft.Dropdown(label=L("music"), value="calm", width=w2,
                            options=[ft.DropdownOption(k, L("music_" + k)) for k in ("calm", "upbeat", "off")])
        music_box = named(music, L("music"), L("music_" + music.value), lambda v: L("music_" + v))
        music_vol = ft.Dropdown(label=L("music_vol"), value="1.0", width=w2,
                                options=[ft.DropdownOption(v, L(k)) for v, k in (("0.6", "vol_low"), ("1.0", "vol_normal"), ("1.6", "vol_loud"))])
        music_vol_box = named(music_vol, L("music_vol"), L("vol_normal"),
                              lambda v: {"0.6": L("vol_low"), "1.0": L("vol_normal"), "1.6": L("vol_loud")}.get(v, v))
        nscenes = ft.Dropdown(label=L("scenes"), value="5", width=w2,
                              options=[ft.DropdownOption(v) for v in ("3", "5", "7", "10")])
        voice = ft.Dropdown(label=L("voice"), value="Kore", width=w2, options=[ft.DropdownOption(v) for v in VOICES])
        nscenes_box = named(nscenes, L("scenes"), nscenes.value)
        voice_box = named(voice, L("voice"), voice.value)
        # remembers its own state: a re-render used to snap it back on and contradict the message
        # Off unless the person turned it on. It used to default ON whenever no key was stored, below the
        # fold of the form: the first thing a new install did was render a stand-in video that looked real,
        # and the sentence explaining why already existed and was never reached. Measured 2026-12-17.
        demo = ft.Switch(label=L("demo"), value=bool(st.get("demo", False)),
                         on_change=lambda e: st.update(demo=bool(e.control.value)))
        hook_sw = ft.Switch(label=L("hook_first"), value=bool(st.get("hook_first", True)),
                            on_change=lambda e: st.update(hook_first=bool(e.control.value)))
        bar = ft.ProgressBar(value=0, visible=False, width=form_w)
        status = ft.Text("")
        # Two Texts, not one with a newline: a single Text is one bidi paragraph, and the ids would be
        # laid out as part of the Arabic sentence above them. Split, each line is its own paragraph and
        # the ids stay left-to-right.
        fb_why = ft.Text("", size=12, color=ft.Colors.AMBER_200)
        fb_ids = ft.Text("", size=12, color=ft.Colors.AMBER_200, text_align=ft.TextAlign.LEFT)
        fb_line = ft.Column([fb_why, fb_ids], spacing=2, visible=False)
        # التحويل يُقال أعلى النموذج لا في أسفله، وفي نفس شكل لافتة التصيير التجريبي. واللافتة خارج
        # العمود القابل للتمرير، فلا يعتمد ظهورها على موضع التمرير: في الأسفل كانت تجلس تحت شريط التنقل
        # (y=528..547 في شاشة 600)، وفي أعلى العمود القابل للتمرير خرجت فوق الشاشة (y=-105 في 480).
        fb_banner = ft.Container(ft.Row([ft.Icon(ft.Icons.SWAP_HORIZ, size=18), fb_line], spacing=8),
                                 padding=CARD_PAD, border_radius=10, visible=False,
                                 bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.AMBER))
        said = st.get("fallback_notice") or ""
        if said:
            # ما قيل مرة يبقى بعد انتهاء التشغيل: أول إعادة رسم لا تمحوه
            said_lines = said.split("\n")
            fb_why.value = said_lines[0]
            fb_ids.value = said_lines[1] if len(said_lines) > 1 else ""
            fb_line.visible = True
            fb_banner.visible = True
        notice = ft.Column([], spacing=8, visible=False)
        btn = ft.FilledButton(L("generate"), icon=ft.Icons.AUTO_AWESOME)

        def clear_idea_err(e=None):
            if idea_note.value != L("idea_hint"):
                idea_note.value = L("idea_hint")
                idea_note.color = ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE)
                try:
                    idea_note.update()
                except Exception:
                    pass
        idea.on_change = clear_idea_err

        def go(e):
            if not (idea.value or "").strip():
                # a dead button is indistinguishable from a slow one: say what it waits for,
                # in the line beside the field, and bring the field back into view
                idea_note.value = L("need_idea")
                idea_note.color = ft.Colors.RED_300
                try:
                    idea_note.update()
                except Exception:
                    render()
                try:
                    if hasattr(form, "scroll_to") and hasattr(page, "run_task"):
                        page.run_task(form.scroll_to, offset=0, duration=200)
                except Exception:
                    pass
                try:
                    if hasattr(page, "run_task"):
                        # Control.focus is a coroutine in Flet 1.1.4. Calling it from this sync handler
                        # built a coroutine and threw it away: the field never took focus and every
                        # blank press logged "RuntimeWarning: coroutine 'FormFieldControl.focus' was
                        # never awaited". A warning on the runner is the app saying it did nothing.
                        page.run_task(idea.focus)
                except Exception:
                    pass
                return
            if not demo.value and not config.get_secret("gemini_key"):
                # never fall back to the stand-in backend: he would get a fake video and no warning
                st["render_problem"] = {"kind": "nokey", "text": friendly(MissingKey("missing API key"), st["lang"])}
                render(); return
            st["host_idea"] = idea.value.strip()
            st["demo"] = demo.value
            st.pop("render_problem", None)
            p = Project(idea=idea.value.strip(), lang=lang.value, aspect=aspect.value, tone=tone.value, voice=voice.value,
                        music=music.value, music_volume=float(music_vol.value), hook_first=bool(hook_sw.value),
                        logo_path=config.load_settings().get("logo_path", ""))
            run_project(p, bar, status, int(nscenes.value), fb_banner)
        btn.on_click = go
        if st.get("render_problem"):
            notice.controls = list(notice.controls) + [
                problem_card(st["render_problem"],
                             lambda prob: run_project(prob["project"], bar, status, int(nscenes.value), fb_banner)
                             if prob.get("project") is not None else go(None),
                             switch=lambda prob: switch_voice(prob, bar, status, int(nscenes.value), fb_banner),
                             text_switch=lambda prob: switch_text(prob, bar, status, int(nscenes.value), fb_banner))]
            notice.visible = True
        # Said on the form, above the fold, before the tap: what is missing and the two ways to go on.
        key_note = ft.Text(friendly(MissingKey("missing API key"), st["lang"]), size=12,
                           color=ft.Colors.AMBER_200, visible=not config.get_secret("gemini_key"))
        form = ft.Column([idea_box, idea_note, key_note, ft.Row([lang_box, aspect_box], wrap=True),
                          ft.Row([voice_box, nscenes_box], wrap=True), tone_box,
                          ft.Row([music_box, music_vol_box], wrap=True), hook_sw, demo, btn,
                          bar, status, notice], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
        prob = st.get("render_problem")
        if prob and not prob.get("shown"):
            prob["shown"] = True
            show_problem_card(form, to_end=True)
        # the fourth view to agree on where the column is: the form keeps its own 410px measure inside the
        # reading column, so its fields start on the same left edge as the caption box and the settings form
        return reading_column(ft.Column([fb_banner, form], spacing=8, expand=True))

    def no_project_open():
        """What to say when nothing is open.

        "No projects yet" is only true when there are none. With projects on disk the honest line is that one
        has to be opened first - the old text told a user with three projects that he had none.
        """
        # The same shape the Projects empty state uses: one line, centred in the reading column, in the
        # middle of the page. Pinned to the top of an otherwise empty page it read as a subtitle under the
        # title, which is why the two empty states looked like different apps.
        return reading_column(ft.Column([ft.Text(L("pick_project") if list_projects() else L("no_projects"),
                                                 size=18)],
                                        alignment=ft.MainAxisAlignment.CENTER, expand=True))

    def publish_view():
        p = st["current"]
        if not p:
            return no_project_open()
        head = dir_text(p.title or p.idea, is_rtl(st["lang"]), size=20, weight=ft.FontWeight.BOLD)
        pbar = ft.ProgressBar(value=0, visible=False)
        pstatus = ft.Text("")
        top = []
        if p.backend == "stand-in":
            top.append(ft.Container(ft.Row([ft.Icon(ft.Icons.SCIENCE, size=18),
                                            dir_text(L("stand_in_help"), is_rtl(st["lang"]), size=13, expand=True)],
                                           spacing=8),
                                    padding=CARD_PAD, border_radius=10,
                                    bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.RED_400)))
        if p.stage_claim() != "video":
            # a run that was closed or that failed mid-way lands here, with one tap to finish it
            # البطاقة تصف الحالة التي قبل الضغط: زرها يُخفي السطر والزر قبل أن يعمل، وإلا بقيت تقول
            # "توقف قبل الفيديو" فوق تشغيل جارٍ وزرها حي يبدأ تشغيلاً ثانياً للمشروع نفسه - تشغيلان
            # يكتبان الملف ذاته. قيس 2026-12-14 على 360: "Writing script 0%" وتحته البطاقة وزرها.
            # وشريط التقدم يبقى ظاهراً: هو الشيء الوحيد الذي يحتاجه الشخص بعد الضغط.
            # The cause and the action go into the same Text, not into new rows: the browser gate caught two
            # extra rows pushing the text-switch button under the bottom bar on a 430-wide screen ("the switch
            # button is under the bottom bar: y=767 h=32, bar top 720"). Same number of controls, same height.
            # Only when no problem card is on screen: that card already says the cause and, for a spent
            # allowance, when it returns. Saying it twice pushed the switch button one pixel under the bottom
            # bar (y=721 against bar top 720) - the browser gate measured exactly that.
            why = "" if st.get("render_problem") else " ".join(
                stopped.progress_sentences(p, st["lang"]) + stopped.resume_sentences(p, st["lang"]))
            hint_text = (L("resume_hint") + " " + why).strip()
            resume_hint = ft.Column([ft.Text(hint_text, size=12),
                                     ft.Row([ft.FilledButton(L("continue"), icon=ft.Icons.PLAY_ARROW,
                                                             on_click=lambda e: (_hide_then(resume_hint),
                                                                                 run_project(p, pbar, pstatus)))],
                                            spacing=8, wrap=True)], spacing=6)
            top.append(ft.Container(ft.Column([resume_hint,
                                               ft.Row([pbar, pstatus], spacing=8, wrap=True)], spacing=6),
                                    padding=CARD_PAD, border_radius=10,
                                    bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.BLUE)))
        if st.get("render_problem"):
            prob = st["render_problem"]
            top.append(problem_card(prob, lambda prob: run_project(prob["project"], pbar, pstatus)
                                    if prob.get("project") is not None else None,
                                    switch=lambda prob: switch_voice(prob, pbar, pstatus),
                                    text_switch=lambda prob: switch_text(prob, pbar, pstatus)))

        cover = cover_src(p)
        # a poster frame is the play control everywhere else in the world: the picture plays the
        # video, and the text button stays for keyboard focus and screen readers
        # a wired picture with no mark on it is an affordance nobody finds: the badge says press me
        cover_row = ([ft.GestureDetector(
                        content=ft.Stack([
                            ft.Image(src=cover, width=fit(180), fit=ft.BoxFit.CONTAIN, border_radius=8,
                                     semantics_label=L("play_video")),
                            ft.Container(ft.Icon(ft.Icons.PLAY_CIRCLE_FILL, size=40, color=ft.Colors.WHITE),
                                         padding=6)],
                            alignment=ft.Alignment.BOTTOM_RIGHT),
                        on_tap=lambda e: open_target(p.video_path))] if cover else [])
        # a file path is a debugging detail and the file name is a content hash, so neither reaches
        # the screen: the project owns the video and the heading above already names it
        # The row is a claim about a file, so it is checked against the file. Measured 2026-12-13 at 360
        # (/downloads/look_en_project_360.png): a project whose video had been deleted still showed
        # "Video - Saved in this project" with Play and Open folder under it, beside a resume card saying the
        # run had stopped before its video. The stored path was being read as if it were a file - the same
        # family as the "Video ready" stage (5ef65c0). A video that is not there gets no row, no Play and no
        # Open folder; the resume card above already says what happened and what Continue does.
        info_col = ([ft.Text(L("video"))] + cover_row + [
                    ft.Text(L("video_kept"), size=13),
                    ft.Row([ft.TextButton(L("play"), icon=ft.Icons.PLAY_ARROW, on_click=lambda e: open_target(p.video_path)),
                            ft.TextButton(L("open_folder"), icon=ft.Icons.FOLDER_OPEN,
                                          on_click=lambda e: open_target(p.video_path, folder=True))], spacing=8, wrap=True)]
                    if p.video_path and os.path.exists(p.video_path) else [])
        # The field follows the interface's direction, not the caption's own script. In the Arabic screen the
        # floating label sits at the column's right edge; letting the text follow the caption left a Latin
        # caption hugging the far left of the box, an inch away from its own label.
        cap_rtl = is_rtl(st["lang"])
        cap = ft.TextField(label=L("caption"), value=p.caption_text, multiline=True, min_lines=2, max_lines=4, width=fit(760),
                           rtl=cap_rtl, text_align=ft.TextAlign.RIGHT if cap_rtl else ft.TextAlign.LEFT)
        # Flet paints a field's floating label onto its canvas and exposes no semantics node for it, so a
        # screen reader reads this box as unlabelled. The wrapper is the node the label needs.
        cap_box = ft.Semantics(label=L("caption"), textfield=True, content=cap)

        def save_caption(e):
            p.caption_text = (cap.value or "").strip()
            try:
                naming.save_project(p, OUT)
            except OSError as ex:
                snack(friendly(ex, st["lang"])); return
            snack(L("done"))

        info_col += [ft.Row([cap_box, ft.TextButton(L("save"), icon=ft.Icons.SAVE, on_click=save_caption)], spacing=8, wrap=True)]
        # The sentence about a cut caption belongs where the caption can be changed. The row's marker says
        # "this one will be cut" and its tooltip is a hover on a desktop; here the user is already in the box
        # that fixes it, so the numbers are on screen while he types. Same words as the publish result line,
        # same numbers, from the same fit.
        cut_fits = []
        for _pid in PLATFORMS:
            _cf = publish_export.caption_fit(_pid, p.caption_text or p.title, p.hashtags)
            if _cf["truncated"]:
                cut_fits.append((_cf, _pid))
        if cut_fits:
            _cf, _pid = max(cut_fits, key=lambda t: t[0].get("lost") or 0)
            if _cf["cut"] == "tags":
                _n = len(_cf["dropped_tags"])
                _said = L("warn_tag" if _n == 1 else "warn_tags").format(dropped=_n, limit=_cf["limit"])
            else:
                _said = L("warn_caption").format(limit=_cf["limit"], lost=_cf["lost"])
            _names = ", ".join(isolate(platform_name(st["lang"], x), cap_rtl) for _, x in cut_fits)
            info_col.append(ft.Text(f"\u26a0 {_said}{DOT}{_names}", size=12, color=ft.Colors.ORANGE))
        if p.variants:
            # extra renders of the same project, kept under it instead of becoming new projects.
            # below the caption box: the field's floating label draws above its top edge.
            info_col.append(ft.Text(L("variants_ready").format(list=", ".join(sorted(p.variants))),
                                    size=12, color=ft.Colors.OUTLINE))
        info = ft.Column(info_col, spacing=2, horizontal_alignment=ft.CrossAxisAlignment.START)
        # rtl=False keeps the date readable when the app language is Arabic
        # the leading LRM keeps the date in reading order inside an RTL page
        # One edge for the label and the value: in Arabic both sit at the field's right, so the field is rtl
        # there. The leading LRM still keeps the date itself in reading order inside a right-to-left line.
        when_rtl = is_rtl(st["lang"])
        default_when = (datetime.datetime.now() + datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
        # The hints stay Latin in both languages on purpose: they describe the shape of the digits he has to
        # type - YYYY-MM-DD, HH:MM - not the language of the interface, and a translated hint would be telling
        # him to type something the parser does not accept. This is not untranslated copy; do not "fix" it.
        hint_date, _, hint_time = L("when_hint").partition(" ")
        if when_rtl:
            # Two fields rather than one, and the reason is the whitespace. Inside "2030-01-02" the hyphens
            # sit between numbers and resolve into the number run, as the colon does in "09:30", so each half
            # is one directional run and cannot reorder. The space between the two runs is what takes the
            # paragraph's direction, and it laid them out right to left: the field read "09:30 2030-01-02".
            # Removing the whitespace removes the ambiguity; isolating the value only hid it, and only for
            # the value the field opened with. This page reads right to left, so the first field is the
            # rightmost: the date on the right, the time to its left.
            d0, _, t0 = default_when.partition(" ")
            # the date needs the wider box: ten characters against five, and the pair has to fit 312px at
            # 360 - the time box takes a literal width because fit() would floor it at 160 and squeeze the
            # date, which left the date field narrower than the time field
            when_date = ft.TextField(hint_text=hint_date, value=d0, width=fit(176), rtl=True,
                                     text_align=ft.TextAlign.RIGHT)
            when_time = ft.TextField(hint_text=hint_time, value=t0, width=120, rtl=True,
                                     text_align=ft.TextAlign.RIGHT)
            when_box = ft.Semantics(label=L("when"), textfield=True,
                                    content=ft.Row([when_date, when_time], spacing=8, tight=True, rtl=when_rtl))
            when_fields = (when_date, when_time)

            def when_text():
                """The two halves as one value. An empty half leaves something that does not parse, so a
                half-typed time can never be scheduled as though it were a real one."""
                return f"{clean_when(when_date.value or '')} {clean_when(when_time.value or '')}".strip()
        else:
            when = ft.TextField(label=L("when"), hint_text="\u200e" + L("when_hint"), value=default_when,
                                width=fit(320), rtl=False, text_align=ft.TextAlign.LEFT)
            when_box = ft.Semantics(label=L("when"), textfield=True, content=when)
            when_fields = (when,)

            def when_text():
                return clean_when(when.value)
        def cut_note(pid):
            """The sentence to say when this platform will shorten the caption, or None.

            It is a string, not a widget, because it is no longer a third line in the row. Measured on this
            screen: a row is 64px without a note, 77px with a one-line note and 93px with one that wraps, so a
            third line makes the row's height a function of the caption - and the list is what the user scans,
            thirteen rows at a fixed height. The row carries a marker; the sentence is carried by the row's
            tooltip and by the confirmation when the row's own Schedule is pressed.
            """
            cf = publish_export.caption_fit(pid, p.caption_text or p.title, p.hashtags)
            if not cf["truncated"]:
                return None
            if cf["cut"] == "tags":
                n = len(cf["dropped_tags"])
                return L("warn_tag" if n == 1 else "warn_tags").format(dropped=n, limit=cf["limit"])
            return L("warn_caption").format(limit=cf["limit"], lost=cf["lost"])

        rows = []
        for pid, plat in PLATFORMS.items():
            def sched(e, pid=pid):
                try:
                    w = datetime.datetime.strptime(when_text(), "%Y-%m-%d %H:%M")
                except ValueError:
                    snack(L("bad_time")); return
                # الوقت الذي مضى ليس جدولة: الطابور يُطلق كل ما حان وقته، فسطر بتاريخ أمس يُنشر الآن -
                # أو يقول له "صدّر وانشر بيدك" الآن - تحت تاريخ يظنه ما زال أمامه. قيس 2026-12-14 على 1440:
                # "2026-12-13 09:00" في يوم 2026-12-14 قُبل وأُكِّد بالجدولة نفسها.
                if w <= datetime.datetime.now():
                    snack(L("time_passed")); return
                # A queue that cannot be written must not look queued. add() writes schedule.json; nothing
                # caught a failure there, so a read-only home or a full disk raised out of this handler, no
                # confirmation appeared, and the screen said nothing at all - he pressed Schedule and never
                # learned whether the post is going out.
                try:
                    it = scheduler.add(naming.project_file(p, OUT), pid, w, title=p.title or p.idea)
                except OSError:
                    snack(L("schedule_not_saved")); return
                ui_rtl = is_rtl(st["lang"])
                # a platform with no account cannot be posted to: at that time the app exports the pack and
                # the reminder says so. "Scheduled" there promised a post it was never going to make.
                said = L("kind_post") if it.get("promised") == "post" else L("kind_remind")
                snack(f"{isolate(platform_name(st['lang'], pid), ui_rtl)}: {said} {isolate(f'{w:%Y-%m-%d %H:%M}', ui_rtl)}")
            linked = manager.is_linked(pid)
            state_of_link = manager.link_state(pid)
            def act(e, pid=pid):
                # a failed export or post must say why, not crash the handler
                try:
                    r = manager.publish(p, pid, naming.export_dir(p, OUT))
                except Exception as ex:
                    snack(f"{platform_name(st['lang'], pid)}: {friendly(ex, st['lang'])}"); return
                line = (f"{isolate(platform_name(st['lang'], pid), is_rtl(st['lang']))}: "
                        f"{export_line(r['status'], r.get('checks') or [], st['lang'], platform_name(st['lang'], pid))}")
                if r.get("error"):
                    # a direct post that fell back to an export: say why, in the app's own words
                    err = str(r["error"]).lower()
                    why = ("post_auth" if ("401" in err or "403" in err or "unauthor" in err or "forbidden" in err)
                           else "post_net" if ("network" in err or "timed out" in err or "connection" in err or "getaddr" in err)
                           else "post_failed")
                    if why == "post_failed" and r.get("error"):
                        # The platform has already answered. Its words are the only part of this the user can
                        # act on ("larger than 50 MB", "unsupported codec"), so they ARE the sentence - the
                        # app's own "the post was not accepted" is a guess at a reason it does not know, and
                        # it used to be printed in front of the answer (2026-12-15).
                        line += DOT + isolate(str(r["error"])[:160], is_rtl(st["lang"]))
                    else:
                        # the two the app does understand: a refused login, and a network that was not there
                        line += DOT + L(why)
                snack(line)
            def link_dlg(e, pid=pid):
                plat_ = PLATFORMS[pid]
                fields = [ft.TextField(label=f, password=("token" in f or "secret" in f or "password" in f), can_reveal_password=True,
                                      text_align=ft.TextAlign.RIGHT if is_rtl(st["lang"]) else ft.TextAlign.LEFT) for f in plat_.fields]
                def ok(ev):
                    try:
                        manager.link(pid, {f.label: f.value for f in fields if f.value})
                    except OSError as ex:
                        snack(friendly(ex, st["lang"])); return
                    page.pop_dialog(); render(); snack(L("done"))
                page.show_dialog(ft.AlertDialog(title=ft.Text(plat_.name), content=ft.Column(fields + [ft.Text(L("link_help"), size=12, text_align=ft.TextAlign.RIGHT if is_rtl(st["lang"]) else ft.TextAlign.LEFT, width=fit(360))], tight=True, width=fit(360)),
                                                actions=[ft.TextButton(L("cancel"), on_click=lambda ev: page.pop_dialog()), ft.FilledButton(L("save"), on_click=ok)]))
            def do_variant(e, pid=pid):
                """Render this project at the aspect the platform wants, as a variant of the same project."""
                target = next((a for a in PLATFORMS[pid].aspects if a != p.aspect), None)
                if not target:
                    return

                def work():
                    try:
                        out = render_variant(p, target, OUT)
                        p.variants[target] = out
                        naming.save_project(p, OUT)
                        st["current"] = p
                        snack(L("variant_done").format(aspect=isolate(target, is_rtl(st["lang"]))))
                    except Exception as ex:
                        snack(friendly(ex, st["lang"]))
                    render()
                threading.Thread(target=work, daemon=True).start()

            target = next((a for a in plat.aspects if a != p.aspect), None)
            has_variant = any((p.variants or {}).get(a) and os.path.exists(p.variants[a]) for a in plat.aspects)
            variant_btn = ([ft.FilledTonalButton(L("render_for").format(aspect=target, platform=platform_name(st["lang"], plat.id)),
                                                icon=ft.Icons.ASPECT_RATIO, on_click=do_variant)]
                           if target and not has_variant and p.aspect not in plat.aspects else [])
            # Every row ends with the same two controls in the same places: Schedule, then the filled one.
            # The filled control is the row's primary path, which on an unlinked direct-publish platform is
            # linking the account: that is what turns this row from "can only export" into "can publish".
            # Exporting stays on the row as a plain text button, the fallback it is. The optional actions
            # (render a variant, export) go on their own line above that pair, so scanning eleven rows never
            # means hunting for where the main button moved to.
            if plat.mode == "direct" and not linked:
                filled = ft.FilledTonalButton(L("link"), on_click=link_dlg)
                extras = variant_btn + [ft.TextButton(L("export"), on_click=act)]
            else:
                filled = ft.FilledTonalButton(L("direct") if linked else L("export"), on_click=act)
                extras = variant_btn
            pair = [ft.TextButton(L("schedule"), icon=ft.Icons.SCHEDULE, on_click=sched), filled]
            trail = extras + pair
            # the status says what this row can do right now: an unlinked direct-publish platform
            # can only export, so promising "Direct publish" beside an Export button is a lie
            if plat.mode == "direct":
                # three states, not two: linked, never linked, and linked-then-refused. Saying "Not linked" to
                # a man who just linked the account reads as if his tap did nothing; the platform's refusal is
                # the fact, and it is the one he can act on.
                if linked:
                    status_line = L("linked")
                elif state_of_link == "refused":
                    status_line = L("token_refused")
                elif state_of_link == "unverified":
                    # he linked and nothing has checked it: saying "Not linked" would read as if his tap did
                    # nothing, and saying "Linked" is a claim no platform made. This is the third state.
                    status_line = L("token_unverified")
                else:
                    status_line = L("not_linked")
            else:
                status_line = L("manual_only")
            note = cut_note(pid)
            # a marker, not a line: the row's height stays the same whether or not this platform will cut the
            # caption, which is what lets the list keep one row height. The sentence is one hover away.
            status_line = f"{status_line}   \u26a0" if note else status_line
            sub = ft.Column([ft.Container(content=ft.Text(status_line), tooltip=note or None)],
                            spacing=1, tight=True)
            if wide_screen():
                # the row's content lines up with the caption box above it, edge for edge. A ListTile's own
                # content padding inset the name and the buttons from the column's edges, so the rows read as
                # a separate, narrower block from the boxes over them - which is what made the row look
                # disconnected at 1440 rather than the gap between a name and its actions
                rows.append(ft.ListTile(title=ft.Text(platform_name(st["lang"], plat.id)), subtitle=sub,
                                        content_padding=ft.Padding(0, 0, 0, 0),
                                        trailing=ft.Row(trail, spacing=BTN_GAP, tight=True)))
            else:
                # phone width: actions wrap under the name instead of squeezing it
                # no icon: the same play triangle on eleven different platforms distinguishes
                # nothing, and a made-up mark would claim a brand asset we do not have
                # the same marker, not a third line: at phone width the row keeps its name and status lines
                # whether or not this platform will cut the caption, and the sentence is the row's tooltip
                rows.append(ft.Container(ft.Column([
                    ft.Text(platform_name(st["lang"], plat.id), weight=ft.FontWeight.BOLD),
                    ft.Container(content=ft.Text(status_line, size=12, color=ft.Colors.OUTLINE),
                                 tooltip=note or None)] + (
                    [ft.Row(extras, wrap=True, spacing=4)] if extras else []) + [
                    ft.Row(pair, spacing=4)], spacing=4, tight=True),
                    padding=ft.Padding(4, 8, 4, 8)))
        def to_edit(e):
            st["view"] = 4; render()
        # the TextField's floating label sits above its box, so it needs room below the caption
        host_url = config.load_settings().get("host_url", "").strip()

        def rerender_host(e):
            """Re-render this finished project on the host and land the result back in the same project
            file, so one video never turns into two entries in the projects list."""
            from ..server.client import render_remote

            def work():
                try:
                    mp4 = naming.video_file(p, OUT)
                    js = naming.project_file(p, OUT)
                    tmp = os.path.join(OUT, naming.stem(p, OUT) + ".host.json")
                    render_remote(host_url, p.idea, mp4, config.get_secret("host_token") or None, p.lang, p.aspect,
                                  scenes=max(1, len(p.scenes)), demo=not config.get_secret("gemini_key"),
                                  project_out=tmp, project=p if p.scenes else None)
                    fresh = Project.load(tmp)
                    fresh.id = p.id          # same project, same entry in the list
                    fresh.video_path = mp4
                    fresh.stage = "video"
                    saved_as = naming.save_project(fresh, OUT)   # the host may have titled it: follow the title
                    if os.path.abspath(saved_as) != os.path.abspath(js) and os.path.exists(js):
                        os.remove(js)
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    st["current"] = fresh
                    snack(L("done"))
                except Exception as ex:
                    snack(friendly(ex, st["lang"]))
                render()
            threading.Thread(target=work, daemon=True).start()

        host_btn = [ft.TextButton(L("rerender_host"), icon=ft.Icons.CLOUD_UPLOAD, on_click=rerender_host)] if host_url else []
        when_row = ft.Container(ft.Row([ft.TextButton(L("edit"), icon=ft.Icons.EDIT, on_click=to_edit)] + host_btn, wrap=True),
                                padding=ft.Padding(0, 16, 0, 0))
        # the whole screen scrolls as one column: with the header fixed and only the platform list scrolling,
        # a phone left the list about 280px (193px of scroll viewport) under a 540px header
        # the time field belongs to the Schedule button on each row, so it sits with them and says so
        # in Arabic the field's label sits above the box, on the right edge: the two fields are laid out
        # right to left and neither carries a label of its own
        sched_head = [ft.Text(L("when_help"), size=12, color=ft.Colors.OUTLINE)]
        if when_rtl:
            sched_head.append(ft.Text(L("when"), size=12, width=fit(320), text_align=ft.TextAlign.RIGHT,
                                      color=ft.Colors.OUTLINE))
        sched_box = ft.Column(sched_head + [when_box], spacing=4, tight=True)
        # one content column with a ceiling: the notice, the caption and the platform rows all
        # share one width, so a row's name and its buttons stay inside a single reading column
        inner = ft.Column([head] + top + [info, when_row, sched_box] + rows, spacing=6, tight=True)
        # 760 is a reading measure, not a page width: it is roughly the line length a caption should be read
        # at, so it stays. What looked unfinished at 1440 was the column pinned to the left with 656px of
        # nothing beside it, so the column is centred in whatever window it is in. On a phone it already
        # fills the width, so this changes nothing there.
        scroller = ft.Column([ft.Container(content=inner, width=fit(760))], spacing=0,
                             scroll=ft.ScrollMode.AUTO, expand=True,
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                             on_scroll=on_list_scroll, scroll_interval=100)
        # a fresh list starts at an offset nobody knows, so it must not inherit the last view's
        scroll_state["col"], scroll_state["pixels"] = scroller, None
        prob = st.get("render_problem")
        if prob and not prob.get("shown"):
            prob["shown"] = True
            show_problem_card(scroller, to_end=False)
        return scroller

    def settings_view():
        stg = config.load_settings()
        key = ft.TextField(label=L("api_key"), password=True, can_reveal_password=True, value="", width=fit(420),
                           hint_text="••••••" if config.get_secret("gemini_key") else "")
        # one control width per column: the dropdown was 200 while every field under it was 420, and as
        # the first control in the form it set a width nothing else followed
        ui = ft.Dropdown(label=L("ui_language"), value=st["lang"], width=fit(420),
                         options=[ft.DropdownOption("en", "English"), ft.DropdownOption("ar", "العربية")])
        tmodel = ft.TextField(label=L("text_model"), value=stg.get("text_model", ""), width=fit(420), text_align=ft.TextAlign.LEFT)
        ttsmodel = ft.TextField(label=L("tts_model"), value=stg.get("tts_model", ""), width=fit(420), text_align=ft.TextAlign.LEFT)

        logo = ft.TextField(label=L("logo"), value=stg.get("logo_path", ""), width=fit(420), text_align=ft.TextAlign.LEFT)

        # what this key can actually use, filled in by Test key: he picks a model by reading it, not by guessing
        models_box = ft.Column([], spacing=4, visible=False)

        host = ft.TextField(label=L("host"), value=stg.get("host_url", ""), width=fit(420), text_align=ft.TextAlign.LEFT)
        htok = ft.TextField(label=L("host_token"), password=True, can_reveal_password=True, width=fit(420))

        def test_key(e):
            k = (key.value or config.get_secret("gemini_key") or "").strip()
            if not k:
                snack(L("key_missing")); return

            def work():
                from ..core.gemini import list_models, pick_available, TEXT_FALLBACKS, TTS_FALLBACKS
                try:
                    names = list_models(k)
                except Exception as ex:
                    snack(friendly(ex, st["lang"])); return
                s0 = config.load_settings()
                text_ok = pick_available(names, ([s0.get("text_model")] if s0.get("text_model") else []) + TEXT_FALLBACKS)
                voice_ok = pick_available(names, ([s0.get("tts_model")] if s0.get("tts_model") else []) + TTS_FALLBACKS)
                # ما يخدمه المفتاح فعلاً، محفوظاً: بطاقة التحويل لا تستطيع نداء الشبكة، فلا تَعِد بموديل
                # لم يُتحقّق أنه متاح. بلا هذا السجل تعود البطاقة إلى سلسلة التطبيق وحدها.
                s0["text_ok"], s0["tts_ok"] = list(text_ok), list(voice_ok)
                config.save_settings(s0)
                models_box.controls = [
                    ft.Text(f"{L('text_model_list')}: {', '.join(text_ok) or L('none_available')}", size=12),
                    ft.Text(f"{L('tts_model_list')}: {', '.join(voice_ok) or L('none_available')}", size=12)]
                models_box.visible = True
                snack(L("key_ok").format(n=len(names)))
                page.update()
            threading.Thread(target=work, daemon=True).start()

        def save(e):
            # A Save that could not write must not look saved: the writes below used to run unguarded, so a
            # read-only home raised out of this handler, no confirmation appeared, and the screen said nothing -
            # he pasted his key, saw nothing, and found it gone on the next launch.
            try:
                _save_settings_writes()
            except OSError:
                snack(L("settings_not_saved")); return
            st["lang"] = ui.value; render(); snack(L("done"))

        def _save_settings_writes():
            if htok.value:
                config.set_secret("host_token", htok.value)
            if key.value:
                # قائمة الموديلات التي جُرِّبت كانت لمفتاح آخر: "اختبر المفتاح" يخزّن ما يخدمه هذا المفتاح،
                # وبطاقة التحويل تستعملها لتَعِد بموديل متاح. مفتاح جديد لا يرثها، وإلا وعدت البطاقة
                # بموديل لا يخدمه المفتاح الذي بيده الآن - وعداً قيس على مفتاح غيره. قيس 2026-12-14:
                # مفتاح جديد حُلّ محل القديم وبقيت text_ok/tts_ok كما هي.
                before = (config.get_secret("gemini_key") or "").strip()
                config.set_secret("gemini_key", key.value)
                if key.value.strip() != before:
                    s0 = config.load_settings()
                    s0.pop("text_ok", None); s0.pop("tts_ok", None)
                    # وكذلك ما تعلّمناه من رفض المفتاح القديم: الحجز (صوت انتهى يومه) والقدرات (حد كل
                    # موديل). كلها حقائق عن مفتاح، ولولا مسحها لقال التطبيق لمفتاح جديد "لا طلبات اليوم"
                    # ولنموذج لا يخدمه. قيس 2026-12-14: الحجز والقدرات بقيا بعد تبديل المفتاح.
                    s0.pop("tts_bench", None); s0.pop("tts_caps", None)
                    config.save_settings(s0)
                    forget_bench()
            s = config.load_settings()
            s.update({"ui_lang": ui.value, "logo_path": logo.value.strip(), "host_url": host.value.strip(),
                      "text_model": tmodel.value.strip(), "tts_model": ttsmodel.value.strip()})
            config.save_settings(s)
        return reading_column(ft.Column([ui, key, ft.Row([ft.FilledButton(L("save"), on_click=save),
                                           ft.TextButton(L("test_key"), icon=ft.Icons.KEY, on_click=test_key)],
                                          spacing=BTN_GAP),
                          tmodel, ttsmodel, models_box, logo, host, htok],
                         spacing=16, scroll=ft.ScrollMode.AUTO, expand=True))

    def edit_view():
        p = st["current"]
        if not p:
            return no_project_open()
        boxes, heads, looks = [], [], []
        ui_rtl = is_rtl(st["lang"])

        def align(text):
            return ft.TextAlign.RIGHT if text_rtl(text, ui_rtl) else ft.TextAlign.LEFT

        def shown(text):
            """A field value wrapped in first-strong isolates: without them an English line inside
            the Arabic UI renders its full stop at the front, and he reads his own narration here."""
            return f"\u2068{text}\u2069" if text else text

        def plain(text):
            return (text or "").replace("\u2068", "").replace("\u2069", "")

        def collect():
            """Copy what is on screen into the project before any structural change."""
            for sc, (tt, nn, bb, im), (pal, tr, pz) in zip(p.scenes, boxes, looks):
                sc.title, sc.narration = plain(tt.value), plain(nn.value)
                sc.image_path = plain(im.value).strip()
                sc.bullets = [plain(x).strip() for x in (bb.value or "").splitlines() if plain(x).strip()][:3]
                if pal.value is not None:
                    sc.style = int(pal.value)
                if tr.value:
                    sc.transition = tr.value
                if pz.value is not None:
                    sc.pause = float(pz.value)

        def persist():
            """Write the project, and say so if it cannot be written.

            Every edit handler ends with persist(); render(); snack("done"). Nothing caught a write failure, so a
            read-only home raised out of the handler: no confirmation, no error, and the file on disk still held
            the old text while the screen's copy held the new one - he closes the app and the edit is gone,
            never having been told it was not saved."""
            try:
                naming.save_project(p, OUT)
                return True
            except OSError:
                snack(L("edit_not_saved"))
                return False

        def push_undo(msg):
            """A stack of snapshots, newest last: two deletes undo in reverse order."""
            st.setdefault("undo_stack", []).append({"scenes": copy.deepcopy(p.scenes), "msg": msg})
            arm_undo_timer()

        def arm_undo_timer():
            """Ten seconds after the last edit the whole stack goes; a new edit restarts the clock."""
            old = st.get("undo_timer")
            if old is not None and hasattr(old, "cancel"):
                try:
                    old.cancel()
                except Exception:
                    pass
            timer = getattr(threading, "Timer", None)
            if timer:
                tm = timer(10.0, clear_undo)
                tm.start()
                st["undo_timer"] = tm

        def clear_undo():
            if st.get("undo_stack"):
                st["undo_stack"] = []
                st["undo_timer"] = None
                render()

        def undo(e):
            stack = st.get("undo_stack") or []
            if not stack:
                return
            u = stack.pop()
            p.scenes = u["scenes"]           # palette, transition, bullets and the cached audio come back with it
            if stack:
                arm_undo_timer()             # the step underneath keeps its own ten seconds
            else:
                st["undo_timer"] = None
            if persist(): render(); snack(L("done"))

        def move_scene(i, delta):
            collect()
            j = i + delta
            if not (0 <= j < len(p.scenes)):
                return
            push_undo(L("scenes_reordered"))
            p.scenes[i], p.scenes[j] = p.scenes[j], p.scenes[i]
            if persist(): render(); snack(L("done"))

        def save_look(e):
            collect()
            if persist(): render(); snack(L("done"))

        def add_scene(e):
            collect()
            push_undo(L("scene_added"))
            p.scenes.append(Scene(title=f"{L('scene')} {len(p.scenes) + 1}", style=len(p.scenes) % 5))
            if persist(): render(); snack(L("done"))

        def del_scene(i):
            if len(p.scenes) <= 1:
                snack(L("last_scene")); return
            def yes(ev):
                page.pop_dialog(); collect()
                name = p.scenes[i].title or f"{L('scene')} {i + 1}"
                push_undo(L("scene_deleted_named").format(name=isolate(name, is_rtl(st["lang"]))))
                p.scenes.pop(i)
                if persist(): render(); snack(L("done"))
            page.show_dialog(ft.AlertDialog(
                title=ft.Text(L("delete_scene")), content=ft.Text(L("delete_scene_confirm")),
                actions=[ft.TextButton(L("cancel"), on_click=lambda ev: page.pop_dialog()),
                         ft.FilledButton(L("delete"), on_click=yes)]))

        for i, sc in enumerate(p.scenes):
            # expand, not a fixed 720: a phone screen would push the move and delete buttons off it
            tt = ft.TextField(label=f"{L('scene')} {i + 1}", value=shown(sc.title), text_align=align(sc.title), expand=True)
            nn = ft.TextField(label=L("narration"), value=shown(sc.narration), multiline=True, min_lines=2, max_lines=4,
                              text_align=align(sc.narration), width=fit(720))
            bb = ft.TextField(label=L("bullets"), value=shown("\n".join(sc.bullets)), multiline=True, min_lines=1, max_lines=3,
                              text_align=align(" ".join(sc.bullets)), width=fit(720))
            im = ft.TextField(label=L("image"), value=sc.image_path, text_align=ft.TextAlign.LEFT, width=fit(720))
            boxes.append((tt, nn, bb, im))
            pal = ft.Dropdown(label=L("palette"), width=200, value=str(sc.style % 5),
                              options=[ft.DropdownOption(str(k), L(f"palette_{k}")) for k in range(5)])
            tr = ft.Dropdown(label=L("transition"), width=180, value=sc.transition,
                             options=[ft.DropdownOption(x, L("trans_" + x)) for x in ("fade", "slide", "zoom", "wipe")])
            pz = ft.Dropdown(label=L("pause_after"), width=180, value=PAUSES[min(range(len(PAUSES)), key=lambda k: abs(float(PAUSES[k]) - sc.pause))],
                             options=[ft.DropdownOption(v, f"{v} {L('secs')}") for v in PAUSES])
            looks.append((pal, tr, pz))
            heads.append(ft.Row([tt,
                                 ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip=L("move_up"), disabled=i == 0,
                                               on_click=lambda e, i=i: move_scene(i, -1)),
                                 ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip=L("move_down"),
                                               disabled=i == len(p.scenes) - 1,
                                               on_click=lambda e, i=i: move_scene(i, 1)),
                                 # enabled even on the last scene: the rule is enforced in del_scene, which
                                 # refuses and says why. A greyed button with no reason reads as broken, and
                                 # a disabled widget is not a guard anyway - it only covers this one caller.
                                 ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip=L("delete_scene"),
                                               on_click=lambda e, i=i: del_scene(i))], spacing=4))
        bar = ft.ProgressBar(value=0, visible=False, width=fit(720))   # the narration box's width: the bar reports on it
        status = ft.Text("")
        btn = ft.FilledButton(L("rerender"), icon=ft.Icons.REFRESH)
        add_btn = ft.TextButton(L("add_scene"), icon=ft.Icons.ADD, on_click=add_scene)

        def go(e):
            collect()
            btn.disabled = True; bar.visible = True; page.update()

            def work():
                from ..core.pipeline import get_backend, stage_voice, stage_video
                try:
                    def pv(f): status.value = f"{L('step_voice')} {int(f * 100)}%"; bar.value = f / 2; page.update()
                    def pr(f): status.value = f"{L('step_video')} {int(f * 100)}%"; bar.value = 0.5 + f / 2; page.update()
                    # the voice cache: a scene whose narration did not change is never re-voiced
                    stage_voice(p, get_backend(not config.get_secret("gemini_key")), OUT, pv,
                                cache_dir=os.path.join(OUT, "voice-cache"))
                    stage_video(p, OUT, pr)
                    naming.save_project(p, OUT)
                    st["view"] = 2
                except Exception as ex:
                    snack(friendly(ex, st["lang"]))
                render()
            threading.Thread(target=work, daemon=True).start()
        btn.on_click = go
        cols = []
        for head, (tt, nn, bb, im), (pal, tr, pz) in zip(heads, boxes, looks):
            # the same wrapper the new-project form's seven got: a bare Flet Dropdown carries no semantics
            # node, so on this screen a screen reader heard three controls and none of them had a name. The
            # value is in the name and follows the control, so "Transition Fade" becomes "Transition Wipe".
            pal_box = named(pal, L("palette"), L(f"palette_{pal.value}"), lambda v: L(f"palette_{v}"))
            tr_box = named(tr, L("transition"), L("trans_" + tr.value), lambda v: L("trans_" + v))
            pz_box = named(pz, L("pause_after"), pz.value)
            cols += [head, ft.Row([pal_box, tr_box, pz_box], spacing=8, wrap=True), nn, bb, im, ft.Divider()]
        save_btn = ft.TextButton(L("save"), icon=ft.Icons.SAVE, on_click=save_look)
        stack = st.get("undo_stack") or []
        u = stack[-1] if stack else None

        def paint_undo(entry):
            """The undo bar sits over the page, not in the form.

            It used to be the first thing in the scrolling column, which meant that once the form kept its
            scroll offset the bar was above the fold after every edit made at the bottom - the user kept
            their place and lost the undo. Both of those are worse than the jump they replaced. As an
            overlay it is visible wherever the user is, and it blocks nothing outside its own rectangle.
            """
            page_w = getattr(page, "width", None) or 0
            inset = 12 if page_w <= SNACK_MAX_W + 24 else (page_w - SNACK_MAX_W) / 2
            bar = ft.Container(
                content=ft.Row([ft.Text(entry["msg"]), ft.TextButton(L("undo"), icon=ft.Icons.UNDO, on_click=undo)],
                               spacing=8, wrap=True),
                bgcolor=ft.Colors.SECONDARY_CONTAINER, padding=10, border_radius=8,
                left=inset, right=inset, top=UNDO_TOP, on_click=lambda e: None)
            st["undo_bar"] = bar
            page.overlay.append(bar)

        if u:
            paint_undo(u)
        undo_bar = []
        # a spacer first: a floating label is drawn above its field's box, and at the top of a
        # scroll view that half is clipped, so the first scene's label used to read as cut in half
        # the last view to share the reading column: its fields are sized for about 720px, so they sit inside
        # the 760 measure with their labels on the same left edge as every other view
        def remember(e):
            """The form is rebuilt on every structural edit, and a rebuilt scroll view starts at the top.

            Add scene, delete and move all live at the bottom of a long form, so losing the offset threw the
            user back to the top after every single edit and they had to find their place again. The offset is
            kept here and restored by render() once the new view is in the page.
            """
            st["edit_scroll"] = float(getattr(e, "pixels", 0) or 0)

        col = ft.Column([ft.Container(height=18)] + undo_bar + cols +
                        # wrap=True: in Arabic the same three controls are laid out from the right, and the
                        # leading pill was painted past the window edge (measured 2026-12-13 at 360: the
                        # Re-render fill ran from x=248 to the last column, its cap and icon cut off, while
                        # English showed it at x=24 with the page's padding). A row that cannot hold its
                        # controls has to say so by wrapping, not by drawing off the screen.
                        [ft.Row([btn, save_btn, add_btn], spacing=8, wrap=True), bar, status],
                        spacing=10, scroll=ft.ScrollMode.AUTO, expand=True, on_scroll=remember)
        st["edit_col"] = col
        return ft.Container(reading_column(col), padding=ft.Padding(0, 8, 0, 0), expand=True)

    VIEWS = [projects_view, new_view, publish_view, settings_view, edit_view]
    ICONS = [ft.Icons.DASHBOARD, ft.Icons.ADD_CIRCLE, ft.Icons.SEND, ft.Icons.SETTINGS]
    KEYS = ["projects", "new_project", "publish", "settings"]

    def render():
        page.rtl = is_rtl(st["lang"])
        stale = st.pop("undo_bar", None)
        if stale is not None:
            try:
                page.overlay.remove(stale)
            except ValueError:
                pass
        page.controls.clear()
        nav = ft.NavigationBar(selected_index=min(st["view"], 3) if st["view"] != 4 else 2, destinations=[
            ft.NavigationBarDestination(icon=ICONS[i], label=L(KEYS[i])) for i in range(4)],
            on_change=lambda e: (st.update(view=int(e.control.selected_index)), render()))
        body = ft.Container(VIEWS[st["view"]](), padding=24, expand=True)
        title = ft.Container(ft.Text(L("app"), size=22, weight=ft.FontWeight.BOLD), padding=ft.Padding(24, 16, 24, 0))
        # the body is stretched across the window so a view can centre its own column inside it: without
        # this the body is as wide as its content and every view sits against the left edge
        parts = [title]
        reset = st.pop("settings_reset", "")
        if reset:
            # one line, once: the app opened with defaults because it could not read the settings file, and
            # that is the user's business, not an internal detail
            parts.append(ft.Container(ft.Text(L("settings_reset").format(name=reset), size=12),
                                      padding=ft.Padding(24, 0, 24, 8)))
        parts += [body, nav]
        page.controls.append(ft.Column(parts, expand=True,
                                       horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        page.update()
        keep = st.get("edit_scroll") if st["view"] == 4 else 0
        if keep and st.get("edit_col") is not None:
            async def scroll_back():
                # the scrollable element is not in the DOM until the frame that draws it has landed, so a
                # scroll_to issued straight after update() is silently dropped; give the frame its moment
                await asyncio.sleep(0.35)
                try:
                    await st["edit_col"].scroll_to(offset=keep, duration=0)
                except Exception:
                    pass
            page.run_task(scroll_back)

    page.on_resize = lambda e: render()      # keep the publish layout right after a resize or rotation
    render()

    def ticker():
        # 60 s in the app; GEXO_TICK_SECONDS exists so a test can watch the queue run without waiting a
        # minute for the first tick. The default is unchanged, so nothing about the app's behaviour moves.
        wait = float(os.environ.get("GEXO_TICK_SECONDS") or 60)
        while True:
            time.sleep(wait)
            try:
                done = scheduler.run_due(OUT)
                if done:
                    snack(L(ticker_says(done[-1].get("happened"))))
                    # والسطر يجب أن يذهب معه: البطاقة تُبنى من الطابور وقت الرسم، فبلا رسم جديد يبقى
                    # "Scheduled · 1" وزر الإلغاء فوق منشور حدث بالفعل - والضغط عليه يقول "تم الإلغاء"
                    # لشيء وقع. قيس 2026-12-14 على 1440: الشاشة قالت "Exported - post it by hand" وفي
                    # اللحظة نفسها عرضت إلغاء المنشور.
                    render()
            except Exception:
                pass
    if not os.environ.get("GEXO_NO_TICKER"):   # tests drive the app without the background poller
        threading.Thread(target=ticker, daemon=True).start()


def ticker_says(happened):
    """Which sentence the poller says when an item fires, as an i18n key.

    A function so a test can hold it: the wording is user-visible, and an export that has nothing to post is
    a different sentence from an export that is ready to post.
    """
    if happened == "reminded_incomplete":
        return "warn_video"
    if happened == "failed":
        # the queue recorded why; the word for a post that happened is not the word for one that did not
        return "schedule_failed"
    if happened == "uncertain":
        # the queue wrote down that it was about to post and never wrote down what happened: the one word it
        # must not say is "Done", and the one thing it must not do is post again
        return "post_uncertain"
    if happened == "exported":
        # the account is linked and the post still fell back to a pack: the platform refused it, or the shape
        # check stopped it before it was sent. This used to fall through to "done", so the ticker said Done
        # for a post that was never made and a pack waiting in his folder to be posted by hand.
        return "reminded"
    if happened == "missed":
        # it did not go out, and it did not fail: it was too late to post, which is its own sentence
        return "post_missed"
    return "reminded" if happened == "reminded" else "done"


def run(**kw):
    ft.run(main, **kw)
