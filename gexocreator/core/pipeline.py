"""Pipeline: idea -> script -> voice -> video. Each stage is resumable and saves the project."""
from __future__ import annotations
import hashlib, os, shutil, time, wave
from .project import Project, Scene
from . import atomic, naming, pricing
from .gemini import GeminiBackend, MockBackend
from . import config

TRANSITIONS = ["fade", "slide", "zoom", "wipe", "fade"]
CACHE = "voice-cache"


class MissingKey(RuntimeError):
    """A real run was asked for and there is no Gemini key. Never fake the video instead."""


def backend_tag(backend) -> str:
    """Which backend produced a project. Written by the stage that used it, so a stand-in render can
    never be mistaken for real Gemini output on the project screen or in an export pack."""
    return "stand-in" if isinstance(backend, MockBackend) else "gemini"


def get_backend(demo: bool = False, on_fallback=None, text_model: str = ""):
    key = config.get_secret("gemini_key")
    if demo:
        return MockBackend()
    if not key:
        # used to fall back to the mock: the user got a silent stand-in video and no idea why
        raise MissingKey("missing API key")
    s = config.load_settings()
    # on_fallback lets the screen say a model was swapped while it is being swapped
    # a project that switched writer keeps it: the setting is the default, not the law
    return GeminiBackend(key, text_model or s.get("text_model", ""), s.get("tts_model", ""),
                         on_fallback=on_fallback)


GREETINGS = ("in this video", "welcome", "hello", "hi ", "hey ", "today we", "today, we", "let's talk", "i'm ", "i am ",
             "في هذا الفيديو", "مرحبا", "أهلا", "اهلا", "السلام عليكم", "اليوم سوف", "اليوم سنتحدث")
HOOK_MAX_WORDS = 14


def hook_problems(hook: str, narration: str) -> list:
    """Why a hook would not stop a scroll. Empty when it is fine."""
    out = []
    h = (hook or "").strip()
    if not h:
        return ["there is no hook"]
    if len(h.split()) > HOOK_MAX_WORDS:
        out.append(f"the hook is {len(h.split())} words, the limit is {HOOK_MAX_WORDS}")
    if h.lower().startswith(GREETINGS):
        out.append("the hook opens with a greeting or an announcement of the video")
    if not (narration or "").strip().startswith(h):
        out.append("the first scene's narration does not start with the hook")
    return out


def record_spend(p: Project, backend) -> Project:
    """Copy what the backend measured into the record: the tokens as measured, the money as computed.

    Kept apart on purpose. `p.usage` is what the API reported - the model and its token counts. `p.cost` is
    arithmetic on a rate table with the date it was read, so a later reader cannot mistake the second for a
    bill or the first for a guess. A model with no published rate leaves its tokens in `usage` and its name in
    `cost["unknown_models"]`; it never stops a run."""
    # A name of its own: `calls` is what a plain test double tends to call its own request counter, and
    # reading that as a list of measured calls broke a per-minute-limit test on 2026-12-18 ("int object is not
    # iterable"). Anything that is not a list is not this.
    calls = getattr(backend, "usage_calls", None)
    if not isinstance(calls, list) or not calls:
        return p
    p.usage = pricing.measured(calls)
    p.cost = pricing.price(p.usage)
    return p


def stage_script(p: Project, backend, n_scenes=5) -> Project:
    p.backend = backend_tag(backend)
    # The voice model is decided once, when the project is first voiced, and recorded on the project so a
    # later run pins the same one. A line the pinned model cannot read stops the run instead of being
    # spoken by a different model.
    if not p.voice_model and hasattr(backend, "tts_tag"):
        p.voice_model = backend.tts_tag
    if p.voice_model and hasattr(backend, "pin_voice"):
        backend.pin_voice(p.voice_model)
    hook = bool(p.hook_first)
    d = backend.script(p.idea, p.lang, p.tone, n_scenes, hook=hook) if hook else backend.script(p.idea, p.lang, p.tone, n_scenes)
    if hook:
        probs = hook_problems(d.get("hook", ""), (d.get("scenes") or [{}])[0].get("narration", ""))
        if probs:
            # one retry that says what was wrong; then take the best available opening instead of failing
            d2 = backend.script(p.idea, p.lang, p.tone, n_scenes, hook=True,
                                note="The previous attempt was rejected: " + "; ".join(probs) + ". Fix exactly that.")
            if not hook_problems(d2.get("hook", ""), (d2.get("scenes") or [{}])[0].get("narration", "")):
                d = d2
            else:
                d = _repair_hook(d)
        p.hook = (d.get("hook") or "").strip()
    # A title that came back empty used to become the person's own sentence, silently. Measured 2026-12-18:
    # `or p.idea` is exactly how "the title is the idea typed back" happens, and nothing recorded that the
    # model wrote no title. An empty title now falls back to the first scene's title (short, and written by the
    # model), and only then to the idea - with the record saying which of the three it was.
    written = (d.get("title") or "").strip()
    if written:
        p.title, p.title_source = written, "model"
    else:
        first_scene = ((d.get("scenes") or [{}])[0].get("title") or "").strip()
        p.title, p.title_source = (first_scene, "scene") if first_scene else (p.idea, "idea")
    p.caption_text = d.get("caption", "")
    p.hashtags = ["#" + h.strip().lstrip("#").replace(" ", "_") for h in d.get("hashtags", []) if h and h.strip()]
    p.scenes = [Scene(title=s.get("title", ""), narration=s.get("narration", ""), bullets=list(s.get("bullets", []))[:3],
                      style=i % 5, transition=TRANSITIONS[i % len(TRANSITIONS)]) for i, s in enumerate(d["scenes"])]
    # Which model actually wrote these words. The ladder moves under the user on its own (measured 2026-12-17:
    # 3.8-flash -> 3.6 -> 3.5 -> 3.5-lite inside one run, each swap announced in a banner that is gone by the
    # time the video exists), so the record keeps what answered, next to the voice it kept the same way. A call
    # that named no model leaves the earlier record alone rather than blanking it.
    used = (getattr(backend, "last_usage", None) or {}).get("model") or ""
    if used:
        p.text_model_used = used
    record_spend(p, backend)
    p.stage = "script"
    return p


def _repair_hook(d: dict) -> dict:
    """The model ignored the hook rules twice. Use the first sentence of scene 1 as the hook, so the
    video still opens on one short line and the hook field matches the narration."""
    import re
    sc = d["scenes"][0]
    first = re.split(r"(?<=[.!?؟])\s+", (sc.get("narration") or "").strip())[0]
    words = first.split()
    first = " ".join(words[:HOOK_MAX_WORDS])
    d = dict(d); d["hook"] = first
    return d


def wav_duration(path: str) -> float:
    with wave.open(path) as w:
        return w.getnframes() / float(w.getframerate())


MINUTE_WAIT_MAX = 70          # a per-minute refusal longer than this is a different problem, not a pause
MINUTE_TRIES = 2              # how many times one line may be re-asked after such a pause


def _tts_with_pause(backend, text: str, voice: str, out: str, tries: int = MINUTE_TRIES) -> float:
    """Read one line, and if the key's per-minute limit refuses it, wait the pause the API itself named and
    ask again before giving up on the whole run.

    Measured on a real run: a 5-scene project is 5 voice calls back to back, the free tier's lite voice allows
    3 a minute, and the fourth line ended the run with "retry in 27.6s" and a card. Nothing was wrong with the
    project - the app asked faster than the key allows. Waiting is what a person would do, and the number
    waited is the API's own, never a guess. A spent DAILY allowance is not waited out: that one comes back at
    a clock time hours away, and the card offers the voice switch for it."""
    from .gemini import QuotaError

    for attempt in range(tries + 1):
        try:
            return backend.tts(text, voice, out)
        except QuotaError as e:
            wait = float(getattr(e, "retry_after", 0) or 0)
            if getattr(e, "per_day", False) or wait <= 0 or wait > MINUTE_WAIT_MAX or attempt == tries:
                raise
            time.sleep(wait + 1.0)
    raise AssertionError("unreachable")


def _voice_lines(p: Project, backend, workdir: str, cache_dir: str, save, progress, tag: str) -> None:
    for i, sc in enumerate(p.scenes):
        out = naming.scene_audio(p, workdir, i)
        if not (sc.narration or "").strip():
            # A blank line is usually a bad roll, not a refusal: ask the writer once more for that one line
            # before accepting silence. One extra request is cheap next to a scene a person sees and cannot
            # hear (the parent's call, 2026-12-18).
            again = getattr(backend, "line_again", None)
            if again is not None:
                try:
                    more = (again(p, i) or "").strip()
                except Exception:
                    more = ""
                if more:
                    sc.narration = more
                    sc.silent_reason = ""
        if not (sc.narration or "").strip():
            # Measured 2026-12-18 on a five-scene Arabic run: the model returned a scene with no words, the voice
            # stage asked the API to read "", and it answered HTTP 400 "Input string cannot be empty" - the run
            # stopped and the card said only "an error occurred". A blank line owes no request and no money; the
            # scene stays silent and the rest of the video is made.
            sc.duration = 0
            sc.audio_path = ""
            # The record has to say it, or we have traded a crash for a silent scene nobody can account for.
            sc.silent_reason = ("the writer returned no words for this line, and a second ask came back empty"
                                + (f" ({p.text_model_used})" if getattr(p, "text_model_used", "") else ""))
            if save:
                save()
            if progress:
                progress((i + 1) / len(p.scenes))
            continue
        key = os.path.join(cache_dir, hashlib.sha1(f"{tag}|{sc.narration}".encode()).hexdigest() + ".wav") if cache_dir else ""
        if key and os.path.exists(key):
            atomic.copy(key, out)
            sc.duration = wav_duration(out)
        else:
            with atomic.staging(out) as part:      # a kill mid-line leaves nothing at the scene's own name
                sc.duration = _tts_with_pause(backend, sc.narration, p.voice, part)
            sc.voice_model = getattr(backend, "last_usage", {}).get("model") or p.voice_model
            if key:
                atomic.copy(out, key)
        sc.audio_path = out
        if save:
            save()          # a run closed mid-way keeps the scenes it already voiced
        if progress:
            progress((i + 1) / len(p.scenes))



def _remember_bench() -> None:
    """Keep the spent-model clock across restarts: the daily refusal says when it comes back, and forgetting
    it would cost a request to learn the same thing again."""
    from .gemini import bench_snapshot

    try:
        cfg = config.load_settings()
        cfg["tts_bench"] = bench_snapshot()
        config.save_settings(cfg)
    except Exception:
        pass


def _next_live_voice(backend, spent: str) -> str:
    """The first voice in this key's own chain that is not the one that just refused and is not benched."""
    from .gemini import spent_until

    chain = list(getattr(backend, "tts_models", []) or [])
    return next((m for m in chain if m != spent and not spent_until(m)), "")


def stage_proof(p: Project, backend, on_fallback=None) -> Project:
    """One language-only pass between the writer and the voice.

    What gets voiced and captioned is the corrected text, never the draft: a wrong word reaches the voice and
    the burned captions and cannot be fixed afterwards. The writer's own line stays on the scene as
    draft_narration, so a proofread that changed the meaning can be seen rather than argued about. A proofread
    that fails, or comes back the wrong shape, is not a failed project: the draft is used and the notice says
    so. A half-applied proofread would be worse than none, so a bad row rejects the whole answer."""
    if not hasattr(backend, "proofread") or not p.scenes:
        return p
    payload = {"scenes": [{"title": sc.title, "narration": sc.narration, "bullets": list(sc.bullets)}
                          for sc in p.scenes]}
    try:
        fixed = backend.proofread(payload, p.lang)
    except Exception:
        fixed = None
    rows = (fixed or {}).get("scenes") or []
    ok = len(rows) == len(p.scenes) and all(isinstance(r, dict) and (r.get("narration") or "").strip() for r in rows)
    if not ok:
        if on_fallback:
            on_fallback("", "proof_failed", "")
        return p
    # الأرقام لا تُلمس: نصٌّ يُقرأ بصوت ويُكتب في الكابشن، ورقمٌ تغيّر في المراجعة يمرّ إلى الفيديو بلا أن
    # يلاحظه أحد. ردٌّ غيّر رقماً يُرفض كله، كردٍّ ناقص الصفوف تماماً.
    from .proof import numbers_kept
    for sc, row in zip(p.scenes, rows):
        fixed_bullets = row.get("bullets") if isinstance(row.get("bullets"), list) and row["bullets"] else sc.bullets
        if not numbers_kept(sc.narration, sc.bullets, row["narration"], fixed_bullets):
            if on_fallback:
                on_fallback("", "proof_numbers", "")
            return p
    for sc, row in zip(p.scenes, rows):
        sc.draft_narration = sc.narration
        sc.narration = row["narration"].strip()
        if isinstance(row.get("bullets"), list) and row["bullets"]:
            sc.bullets = [str(b) for b in row["bullets"]]
    p.proofed = True
    return p


def stage_voice(p: Project, backend, workdir: str, progress=None, cache_dir: str = "", save=None,
                on_fallback=None) -> Project:
    """Narrate every scene. With a cache_dir the audio is keyed by the backend, the voice and the exact
    narration text, so a re-render re-voices only the scenes whose text changed and reuses the rest -
    new text must never be played over the old recording."""
    os.makedirs(workdir, exist_ok=True)
    # every caller caches, including a direct stage_voice call: without this a caller that forgot the
    # argument paid for every scene again, and run_all was the only place that defaulted it
    cache_dir = cache_dir or os.path.join(workdir, CACHE)
    p.backend = backend_tag(backend)
    # The voice model is decided once, when the project is first voiced, and recorded on the project so a
    # later run pins the same one. A line the pinned model cannot read stops the run instead of being
    # spoken by a different model.
    if not p.voice_model and hasattr(backend, "tts_tag"):
        p.voice_model = backend.tts_tag
    if p.voice_model and hasattr(backend, "pin_voice"):
        backend.pin_voice(p.voice_model)
    # the cache entry is the exact narration text plus what would read it aloud: a scene whose words did
    # not change is never paid for twice, and a changed line re-voices only itself
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
    from .gemini import QuotaError, bench

    # A voice whose daily allowance is gone used to stop the run and leave the choice to a button. Measured on
    # a real run: the pinned voice was spent before the first line, and the only way to a finished video was
    # to press a switch. Now the project moves to the next voice in this key's chain by itself, re-voices
    # every line with it - so the video still has ONE narrator - and the notice says which voice and why.
    # A per-minute refusal is not this: _tts_with_pause waits it out and the model stays.
    for _ in range(1 + len(getattr(backend, "tts_models", []) or [])):
        tag = f"{type(backend).__name__}:{getattr(backend, 'tts_tag', getattr(backend, 'model', ''))}:{p.voice}"
        try:
            _voice_lines(p, backend, workdir, cache_dir, save, progress, tag)
            break
        except QuotaError as e:
            spent = getattr(e, "model", "") or p.voice_model
            if not getattr(e, "per_day", False):
                raise
            bench(spent, time.time() + (getattr(e, "retry_after", None) or 86400))
            _remember_bench()
            nxt = _next_live_voice(backend, spent)
            if not nxt:
                raise                    # nothing left today: the card offers the switch, as before
            p.voice_model = nxt
            if hasattr(backend, "pin_voice"):
                backend.pin_voice(nxt)
            if on_fallback:
                on_fallback(spent, "429 quota: spent for the day", nxt)
            if save:
                save()
    else:
        # ليس عطلاً: حصة اليوم انتهت. الرسالة التي تصل البطاقة تقول ذلك وتقول متى تعود، ولا تسمّي موديلاً
        # لم يختره المستخدم، ولا تترك استثناءً داخلياً يطبع نفسه في واجهة عربية.
        from .gemini import SpentVoice
        raise SpentVoice("no voice model could read this project today", model=p.voice_model or "")
    record_spend(p, backend)
    p.stage = "voice"
    return p


def _cover(p: Project, video_path: str) -> None:
    """A cover still beside the video. A failure here must not lose the video it belongs to.

    Nor may it leave the previous render's cover in its place: the cover is named from the video's path, so a
    re-rendered video with a cover that failed keeps the old file exactly where the pack looks for it, and the
    post goes out with another video's words on its thumbnail. A missing cover is reported; a wrong one is
    not seen at all."""
    from ..video.cover import render_cover, cover_path
    out = cover_path(video_path)
    try:
        render_cover(p, out)
    except Exception:
        try:
            if os.path.exists(out):
                os.remove(out)
        except OSError:
            pass


def _render_atomically(p: Project, out: str, progress=None) -> str:
    """Render to a part file and move it into place only when it is finished.

    A render writes straight through to its output, so a crash at 25% left a valid-looking eleven-second
    mp4 under the finished video's name - the file the app's own "Open folder" button invites the user to
    play, with nothing to say it was a quarter of their video. The project state was honest; the folder was
    not. A part file that is moved on success and deleted on failure keeps the folder as honest as the
    state."""
    import os
    from ..video.render import render_video
    atomic.sweep_parts(out)        # a part left by a killed render is attributable now that it carries the pid
    part = atomic.part_path(out)
    try:
        render_video(p, part, progress)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    try:
        os.replace(part, out)
    except OSError:
        # the move is what a full disk refuses, and the part is a full-length video: leaving it beside the
        # deliverable holds the space the person needs to fix the problem, and no sweep touches it while this
        # process is alive
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    # The frame loop stops a frame short of the end, so a finished video's last report was 97-98% (measured
    # 2026-12-17 in both languages). The file being in place is the fact the number was standing in for.
    if progress:
        progress(1.0)
    return out


def stage_video(p: Project, workdir: str, progress=None) -> Project:
    out = naming.video_file(p, workdir)
    p.video_path = _render_atomically(p, out, progress)
    _cover(p, p.video_path)
    p.stage = "video"
    return p


def render_variant(p: Project, aspect: str, workdir: str, progress=None) -> str:
    """Render the same scenes at another aspect, to its own file.

    Scene audio is per scene and does not depend on the frame size, so nothing is re-voiced:
    the words, the timing and the edits stay exactly as the user left them."""
    import copy
    if aspect == p.aspect:
        raise ValueError("that is the aspect this video already has")
    v = copy.deepcopy(p)
    v.aspect = aspect
    out = naming.video_file(p, workdir, aspect)
    v.video_path = _render_atomically(v, out, progress)
    _cover(v, v.video_path)
    return v.video_path


def run_all(p: Project, workdir: str, demo=False, progress=None, n_scenes=5, cache_dir="",
            on_fallback=None) -> Project:
    """progress(step_name, fraction). Resumable: the stage the project reached is skipped, and voice
    comes back from cache_dir, so a retry after a failure or a restart does not start over."""
    # While the text ladder walks, the progress line moves with it. The script is one request, so there is no
    # fraction of the work - but there is a fraction of the ladder, and that is real: measured 2026-12-18, the
    # screen read "Writing script 0%" at 16s, 31s, 52s and 72s while three models were given up on, so a person
    # could not tell a slow model from a stuck app. The banner still says which swap; the number says how far.
    ladder = {"tried": 0}

    def _ladder_progress(model, reason, nxt):
        ladder["tried"] += 1
        total = max(1, len(getattr(b, "text_models", None) or [1]))
        if progress:
            progress("script", min(0.9, ladder["tried"] / float(total)))
        if on_fallback:
            on_fallback(model, reason, nxt)

    b = get_backend(demo, _ladder_progress, getattr(p, "text_model", ""))
    if getattr(b, "on_fallback", None) is None:
        b.on_fallback = _ladder_progress     # a backend built without the hook still reports its walk
    pr = (lambda step: (lambda f: progress and progress(step, f)))
    if progress: progress("script", None)
    save = lambda: naming.save_project(p, workdir)
    if p.stage == "new":
        stage_script(p, b, n_scenes); save()
    if p.stage == "script" and not getattr(p, "proofed", False):
        # مرة واحدة: مشروع عاد إلى هذه المرحلة لا يُراجع نصه من جديد
        stage_proof(p, b, on_fallback=on_fallback); save()
    if p.stage == "script":
        stage_voice(p, b, workdir, pr("voice"), cache_dir=cache_dir or os.path.join(workdir, CACHE), save=save,
                    on_fallback=on_fallback)
        save()
    stage_video(p, workdir, pr("video"))
    naming.save_project(p, workdir)
    return p
