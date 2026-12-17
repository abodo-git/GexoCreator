"""Headless tests for the Flet app wiring: real control tree, fake page, no browser.

These drive the same handlers a click would, so a broken closure, a missing
control or a wrong argument to the pipeline fails here instead of in the UI.
"""
import dataclasses, datetime, json, os
from types import SimpleNamespace

import flet as ft
import pytest

from gexocreator.core import config
from gexocreator.core import naming
from gexocreator.core.project import Project, Scene
from gexocreator.publish import direct, manager, scheduler
from gexocreator.publish.platforms import PLATFORMS
from gexocreator.ui import app

def _only(tmp_path):
    """The project file, whatever it is called now: a title edit renames the file, so a cached stem goes
    stale the moment the app saves under the new title."""
    return Project.load(str(next((tmp_path / "projects").glob("*.json"))))



# ---------- harness
class FakePage:
    def __init__(self):
        self.controls = []
        self.title = ""
        self.rtl = False
        self.dialogs = []
        self.overlay = []        # the confirmation lives here, not in dialogs: it is painted over the page
        self.updates = 0
        self.theme = None
        self.theme_mode = None
        self.padding = 0
        self.tasks = []          # what the app handed to the page's task runner, in order

    def run_task(self, handler, *a, **k):
        """Flet runs these on the event loop. A test cares that the app asked for a task and which one,
        so record it and call nothing: calling a coroutine function here would build a coroutine nobody
        awaits, which is exactly the bug one of these tests exists to catch."""
        self.tasks.append((handler, a, k))

    def update(self):
        self.updates += 1

    def show_dialog(self, d):
        self.dialogs.append(d)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None


class NoTimer:
    """The editor's undo bar clears itself after ten seconds; tests drive that by hand."""
    def __init__(self, *a, **k):
        pass

    def start(self):
        pass


class SyncThread:
    """Runs the worker inline so a click completes before the test asserts."""

    def __init__(self, target=None, daemon=None, name=None, **kw):
        self.target = target

    def start(self):
        self.target()


def walk(c):
    if isinstance(c, (list, tuple)):
        for x in c:
            yield from walk(x)
        return
    if not isinstance(c, ft.Control):
        return
    yield c
    for f in dataclasses.fields(c):
        if f.name.startswith("_"):
            continue
        v = getattr(c, f.name, None)
        if isinstance(v, (ft.Control, list, tuple)):
            yield from walk(v)


def label_of(ctrl):
    c = getattr(ctrl, "content", None)
    if isinstance(c, str):
        return c
    if isinstance(c, ft.Text) and isinstance(c.value, str):
        return c.value
    t = getattr(ctrl, "title", None)          # ListTile carries its label in .title
    if isinstance(t, ft.Text) and isinstance(t.value, str):
        return t.value
    return ""


def texts(page):
    return [x.value for x in walk(page.controls) if isinstance(x, ft.Text) and isinstance(x.value, str)]


def has_text(page, needle):
    """Anywhere the user can read it: the page, and the overlay painted over it.

    The undo bar moved out of the scrolling form and into page.overlay so that it stays visible wherever the
    user is in a long form. A bar that is on screen is on screen, so the helper looks in both.
    """
    if any(needle in s for s in texts(page)):
        return True
    return any(needle in x.value for x in list(walk(getattr(page, "overlay", None) or []))
               if isinstance(x, ft.Text) and isinstance(x.value, str))


def _everything(page):
    """The page and the overlay painted over it: a control the user can tap is on screen either way."""
    return list(walk(page.controls)) + list(walk(getattr(page, "overlay", None) or []))


def button(page, label, kind=None):
    hits = [c for c in _everything(page)
            if hasattr(c, "on_click") and label_of(c) == label and (kind is None or isinstance(c, kind))]
    assert hits, f"no clickable control labelled {label!r}; saw {[label_of(c) for c in walk(page.controls) if hasattr(c, 'on_click')]}"
    return hits[0]


def by_tooltip(page, tip):
    hits = [c for c in walk(page.controls) if getattr(c, "tooltip", None) == tip]
    assert hits, f"no control with tooltip {tip!r}"
    return hits[0]


def field(page, label):
    hits = [c for c in walk(page.controls)
            if isinstance(c, (ft.TextField, ft.Dropdown)) and getattr(c, "label", None) == label]
    assert hits, f"no field labelled {label!r}; saw {[getattr(c, 'label', None) for c in walk(page.controls) if isinstance(c, (ft.TextField, ft.Dropdown))]}"
    return hits[0]


def when_fields(page):
    """Every field that makes up the publish-at value.

    In English it is one field. In Arabic it is two, date and time, because the space between the two number
    runs is what took the paragraph's direction and drew "09:30 2030-01-02"; each half alone is a single run.
    """
    hits = [c for c in walk(page.controls)
            if isinstance(c, ft.TextField) and getattr(c, "label", None) == "Publish at"]
    if hits:
        return hits
    box = [c for c in walk(page.controls)
           if isinstance(c, ft.Semantics) and getattr(c, "label", None) == "وقت النشر"]
    assert box, "no publish-at box in this page"
    return [c for c in walk([box[0].content]) if isinstance(c, ft.TextField)]


def set_when(page, text):
    """Set the publish-at value the way a person would: a date and a time, each in its own field."""
    parts = text.split(" ")
    fs = when_fields(page)
    assert len(fs) == len(parts), f"{len(fs)} field(s) for {len(parts)} part(s) of {text!r}"
    for f, part in zip(fs, parts):
        f.value = part


def when_value(page):
    return " ".join((f.value or "") for f in when_fields(page)).strip()


def nav(page):
    return next(c for c in walk(page.controls) if isinstance(c, ft.NavigationBar))


def go(page, index):
    bar = nav(page)
    bar.selected_index = index
    bar.on_change(SimpleNamespace(control=bar))


def click(page, ctrl):
    ctrl.on_click(SimpleNamespace(control=ctrl))


def snack_text(page):
    """What the confirmation says. It is a container in the page's overlay, not a dialog: a dialog route
    froze the page under it, and the browser tests hold that it does not any more."""
    assert page.overlay or page.dialogs, "expected a confirmation"
    top = page.overlay[-1] if page.overlay else page.dialogs[-1]
    return " ".join(texts(SimpleNamespace(controls=[top])))


def build(monkeypatch, tmp_path, width=1100):
    monkeypatch.setenv("GEXO_NO_TICKER", "1")
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    monkeypatch.setattr(config, "_keyring", lambda: None)
    monkeypatch.setattr(app, "OUT", str(tmp_path / "projects"))
    monkeypatch.setattr(app, "threading", SimpleNamespace(Thread=SyncThread, Timer=NoTimer))
    p = FakePage()
    p.width = width
    app.main(p)
    return p


@pytest.fixture
def page(tmp_path, monkeypatch):
    return build(monkeypatch, tmp_path)


def fake_pipeline(monkeypatch, **over):
    """Stand-in for run_all: writes a project file with scenes and a fake video."""
    def run_all(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        p.title = over.get("title", "Fake title")
        p.caption_text = over.get("caption", "fake caption")
        p.hashtags = ["#fake"]
        p.scenes = [Scene(title=f"S{i}", narration=f"N{i}", bullets=["a", "b"]) for i in range(2)]
        if progress:
            progress("script", 1.0)
            progress("voice", 1.0)
            progress("video", 1.0)
        os.makedirs(workdir, exist_ok=True)
        v = os.path.join(workdir, p.id + ".mp4")
        open(v, "wb").write(b"x")
        p.video_path = v
        p.stage = "video"
        p.save(os.path.join(workdir, p.id + ".json"))
        return p
    monkeypatch.setattr(app, "run_all", run_all)
    return run_all


def demo_on(page):
    """Turn the demo switch on the way a person would.

    The switch stopped coming up on by itself on 2026-12-17: it defaulted ON whenever no key was stored,
    below the fold, so a new install's first act was a stand-in video that looked real. These tests are
    about the demo run, so they say so instead of inheriting a default that was the defect.
    """
    # Both labels: the Arabic view says "الوضع التجريبي (بدون مفتاح)" and has no "Demo" in it.
    demo = next(c for c in walk(page.controls) if isinstance(c, ft.Switch)
                and ("Demo" in str(c.label) or "التجريبي" in str(c.label)))
    demo.value = True
    return demo


def make_project(page, monkeypatch, **over):
    fake_pipeline(monkeypatch, **over)
    go(page, 1)
    field(page, "Your idea").value = "test idea"
    demo_on(page)
    click(page, button(page, "Generate video"))
    assert has_text(page, over.get("title", "Fake title")), texts(page)


# ---------- tests

def _scheduled_when(items, wall="2030-01-02T09:30:00"):
    """The queue's stored time: the wall clock the user typed, with the zone it was meant in recorded.

    Until 2026-12-11 the queue stored the bare clock. That could not answer which zone was promised, and it
    only fired correctly while the machine's zone stayed put, so the record now carries its offset and these
    assertions check both halves: the clock the user typed is still there, and the zone is recorded with it.
    """
    got = items[0]["when"]
    assert got.startswith(wall), got
    assert datetime.datetime.fromisoformat(got).tzinfo is not None, got
    return got

def test_boots_with_four_views(page):
    assert has_text(page, "GexoCreator")
    labels = [d.label for d in nav(page).destinations]
    assert labels == ["Projects", "New project", "Publish", "Settings"]
    assert has_text(page, "No projects yet")


def test_switching_app_language_persists_and_flips_rtl(page, tmp_path):
    go(page, 3)
    field(page, "App language").value = "ar"
    click(page, button(page, "Save"))
    assert page.rtl is True
    assert [d.label for d in nav(page).destinations] == ["المشاريع", "مشروع جديد", "النشر", "الإعدادات"]
    assert json.loads((tmp_path / "settings.json").read_text())["ui_lang"] == "ar"


def test_settings_saves_host_and_key_without_echoing_secret(page, tmp_path):
    go(page, 3)
    field(page, "Gemini API key").value = "k-123"
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    field(page, "Render host token").value = "tok"
    click(page, button(page, "Save"))
    s = json.loads((tmp_path / "settings.json").read_text())
    assert s["host_url"] == "http://127.0.0.1:9000"
    assert config.get_secret("gemini_key") == "k-123"
    assert config.get_secret("host_token") == "tok"
    # the saved key is never rendered back into the field
    assert all("k-123" != s for s in texts(page))


def test_demo_generate_opens_publish_with_every_platform(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    assert has_text(page, "Fake title")
    for plat in PLATFORMS.values():
        assert has_text(page, plat.name), plat.name
    assert has_text(page, "Not linked")
    assert list((tmp_path / "projects").glob("*.json"))


def test_generate_without_key_and_without_demo_asks_for_key(page, monkeypatch):
    fake_pipeline(monkeypatch)
    go(page, 1)
    field(page, "Your idea").value = "x"
    demo = next(c for c in walk(page.controls) if isinstance(c, ft.Switch) and "Demo" in str(c.label))
    demo.value = False
    click(page, button(page, "Generate video"))
    assert has_text(page, "No Gemini API key yet"), texts(page)


def test_blank_idea_does_not_start_a_job(page, monkeypatch):
    called = []
    fake_pipeline(monkeypatch)
    monkeypatch.setattr(app, "run_all", lambda *a, **k: called.append(a))
    go(page, 1)
    click(page, button(page, "Generate video"))
    assert called == []


def test_a_blank_press_hands_the_focus_to_the_page_instead_of_dropping_it(page, monkeypatch):
    """The blank-idea path brings the field back into view and focuses it so he can type. In Flet 1.1.4
    focus() is a coroutine, so calling it from a sync handler built one and threw it away: the field
    never took focus, and every blank press logged "RuntimeWarning: coroutine 'FormFieldControl.focus'
    was never awaited" on the runner. Two assertions, because there were two faults: the coroutine must
    not be built when nothing will await it, and the focus must actually be asked for."""
    import gc
    import warnings

    fake_pipeline(monkeypatch)
    monkeypatch.setattr(app, "run_all", lambda *a, **k: None)
    go(page, 1)
    page.tasks.clear()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        click(page, button(page, "Generate video"))
        gc.collect()
    dropped = [str(w.message) for w in caught if "never awaited" in str(w.message)]
    assert not dropped, dropped
    focusers = [(h, a, k) for h, a, k in page.tasks if getattr(h, "__name__", "") == "focus"]
    assert focusers, f"the blank press never asked for focus; it asked for {[h for h, _, _ in page.tasks]}"
    # By label, not by identity. Nothing in this harness is attached to a real page, so every control's
    # update() raises and the blank path falls through to render(), which builds a fresh view: the control
    # it focused belongs to the view that handled the click. An identity check against a freshly walked
    # field would be asserting the harness's rebuild, not the fix.
    target = focusers[0][0].__self__
    assert isinstance(target, ft.TextField), target
    assert target.label == "Your idea", f"focus was asked of {target.label!r}, not the idea field"


def test_link_dialog_stores_credentials_and_flips_to_linked(page, monkeypatch):
    """Linking now asks the platform. The verifier is stubbed, never left to the real network in a test."""
    make_project(page, monkeypatch)
    monkeypatch.setitem(direct.VERIFIERS, "telegram", lambda creds: True)
    click(page, button(page, "Link account"))
    dlg = page.dialogs[-1]
    fields = [c for c in walk(dlg) if isinstance(c, ft.TextField)]
    assert [f.label for f in fields] == list(PLATFORMS["telegram"].fields)
    fields[0].value = "bot-token"
    fields[1].value = "42"
    click(page, button(SimpleNamespace(controls=[dlg]), "Save"))
    assert manager.is_linked("telegram")
    assert config.get_secret("telegram_bot_token") == "bot-token"
    assert has_text(page, "Linked")


def test_a_token_the_platform_refuses_at_the_dialog_says_so_on_the_row(page, monkeypatch):
    """The man is standing at the dialog: this is the moment the typo is worth catching."""
    make_project(page, monkeypatch)
    monkeypatch.setitem(direct.VERIFIERS, "telegram", lambda creds: False)
    click(page, button(page, "Link account"))
    dlg = page.dialogs[-1]
    fields = [c for c in walk(dlg) if isinstance(c, ft.TextField)]
    fields[0].value = "bot-token"
    fields[1].value = "42"
    click(page, button(SimpleNamespace(controls=[dlg]), "Save"))
    assert manager.is_linked("telegram") is False
    assert has_text(page, "Not linked · the platform refused this token")


def test_a_platform_with_nothing_to_ask_says_it_has_not_verified(page, monkeypatch):
    """No verifier: the app claims nothing, and it must not tell him his tap did nothing either."""
    make_project(page, monkeypatch)
    monkeypatch.delitem(direct.VERIFIERS, "telegram", raising=False)
    click(page, button(page, "Link account"))
    dlg = page.dialogs[-1]
    fields = [c for c in walk(dlg) if isinstance(c, ft.TextField)]
    fields[0].value = "bot-token"
    fields[1].value = "42"
    click(page, button(SimpleNamespace(controls=[dlg]), "Save"))
    assert manager.is_linked("telegram") is False
    assert has_text(page, "Not linked · not verified yet")


def test_schedule_rejects_bad_time_and_accepts_good_one(page, monkeypatch):
    make_project(page, monkeypatch)
    when = field(page, "Publish at")
    when.value = "not a date"
    click(page, button(page, "Schedule"))
    assert "Invalid time" in snack_text(page)
    assert scheduler.load() == []
    when.value = "2030-01-02 09:30"
    click(page, button(page, "Schedule"))
    items = scheduler.load()
    assert len(items) == 1 and items[0]["platform"] == "telegram"
    _scheduled_when(items)


def test_export_platform_writes_pack_and_reports_status(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    row = next(c for c in walk(page.controls) if isinstance(c, ft.ListTile) and label_of(c) == "TikTok")
    click(page, button(SimpleNamespace(controls=[row]), "Export pack"))
    assert "TikTok: Exported" in snack_text(page)
    packs = list((tmp_path / "projects").glob("*_export/tiktok"))
    assert packs and sorted(os.listdir(packs[0])) == ["caption.txt", "cover.png", "reminder.ics", "spec.json", "video.mp4"]


def test_editor_edits_persist_and_return_to_publish(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    field(page, "Scene 1").value = "Edited title"
    field(page, "Narration").value = "Edited narration"
    field(page, "Bullets (one per line)").value = "one\n\n  two  \nthree\nfour"

    from gexocreator.core import pipeline
    monkeypatch.setattr(pipeline, "get_backend", lambda demo=False, on_fallback=None: object())
    monkeypatch.setattr(pipeline, "stage_voice", lambda p, b, wd, prog=None, cache_dir="": p)

    def fake_video(p, wd, prog=None):
        p.video_path = os.path.join(wd, p.id + ".mp4")
        open(p.video_path, "wb").write(b"x")
        return p
    monkeypatch.setattr(pipeline, "stage_video", fake_video)

    click(page, button(page, "Re-render"))
    saved = _only(tmp_path)
    assert saved.scenes[0].title == "Edited title"
    assert saved.scenes[0].narration == "Edited narration"
    assert saved.scenes[0].bullets == ["one", "two", "three"]
    assert has_text(page, "Fake title") and has_text(page, "Telegram channel")


def test_projects_list_opens_saved_project(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 0)
    assert has_text(page, "Fake title")
    tile = next(c for c in walk(page.controls) if isinstance(c, ft.ListTile))
    click(page, tile)
    assert has_text(page, "Telegram channel")


def test_every_english_string_has_arabic():
    from gexocreator.core.i18n import STRINGS
    assert [k for k in STRINGS["en"] if k not in STRINGS["ar"]] == []


def test_arabic_mode_renders_every_view_without_raw_keys(page, monkeypatch):
    from gexocreator.core.i18n import STRINGS
    keys = set(STRINGS["en"]) | set(STRINGS["ar"])
    go(page, 3)
    field(page, "App language").value = "ar"
    click(page, button(page, "Save"))          # still the English view; Save applies the switch
    fake_pipeline(monkeypatch)
    go(page, 1)
    field(page, "فكرتك").value = "فكرة تجريبية"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "إنشاء الفيديو"))
    assert has_text(page, "Fake title")
    assert [s for s in texts(page) if s in keys] == []
    click(page, button(page, "تعديل المشاهد"))
    assert [s for s in texts(page) if s in keys] == []
    go(page, 3)
    assert [s for s in texts(page) if s in keys] == []


def test_remote_render_sends_host_token_and_loads_returned_project(page, monkeypatch, tmp_path):
    from gexocreator.server import client as hostclient
    go(page, 3)
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    field(page, "Render host token").value = "tok-9"
    click(page, button(page, "Save"))
    seen = {}

    def fake(base, idea, out_path, token=None, lang="en", aspect="16:9", scenes=5, demo=False,
             progress=None, poll=1.0, max_wait=1800, project_out=None):
        seen.update(base=base, token=token, idea=idea, lang=lang, aspect=aspect, demo=demo, project_out=project_out)
        open(out_path, "wb").write(b"x")
        Project(idea=idea, title="Remote title", stage="video").save(project_out)
        if progress:
            progress("video", 1.0)
        return out_path
    monkeypatch.setattr(hostclient, "render_remote", fake)

    go(page, 1)
    field(page, "Your idea").value = "remote idea"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert seen["base"] == "http://127.0.0.1:9000" and seen["token"] == "tok-9"
    assert seen["idea"] == "remote idea" and seen["demo"] is True
    assert has_text(page, "Remote title") and has_text(page, "Telegram channel")
    done = _only(tmp_path)      # the host's file is replaced by the one named for the title it returned
    assert done.video_path.endswith(".mp4") and os.path.exists(done.video_path)


def test_publish_view_plays_video_and_opens_its_folder(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    assert field(page, "Post caption").value == "fake caption"      # the post caption is editable
    calls = []
    monkeypatch.setattr(app, "subprocess", SimpleNamespace(
        TimeoutExpired=Exception, Popen=lambda args: calls.append(args),
        run=lambda args, **kw: (calls.append(args) if args[0] == "xdg-open" else None, SimpleNamespace(returncode=0))[1]))
    click(page, button(page, "Play"))
    click(page, button(page, "Open folder"))
    assert len(calls) == 2 and all(c[0] == "xdg-open" for c in calls)
    assert calls[0][1].endswith(".mp4") and os.path.exists(calls[0][1])
    assert os.path.isdir(calls[1][1]) and calls[1][1] == os.path.dirname(calls[0][1])


def test_play_without_a_video_warns_instead_of_crashing(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    calls = []
    monkeypatch.setattr(app, "subprocess", SimpleNamespace(
        TimeoutExpired=Exception, Popen=lambda args: calls.append(args),
        run=lambda args, **kw: (calls.append(args) if args[0] == "xdg-open" else None, SimpleNamespace(returncode=0))[1]))
    for f in (tmp_path / "projects").glob("*.mp4"):
        f.unlink()
    click(page, button(page, "Play"))
    assert "No video yet" in snack_text(page)
    assert calls == []


def test_open_failure_is_reported_not_raised(page, monkeypatch):
    make_project(page, monkeypatch)
    def boom(args):
        raise OSError("no handler")
    monkeypatch.setattr(app, "subprocess", SimpleNamespace(Popen=boom))
    click(page, button(page, "Play"))
    assert "Could not open" in snack_text(page)


def test_wide_screen_keeps_platform_actions_in_the_row(page, monkeypatch):
    """Every action stays in the row, and the filled slot holds the row's primary path.

    Telegram is a direct-publish platform with no account linked, so the one action that turns this row from
    "can only export" into "can publish" is linking it. Exporting is still on the row, as a plain text button.
    """
    make_project(page, monkeypatch)
    tile = next(c for c in walk(page.controls) if isinstance(c, ft.ListTile) and label_of(c) == "Telegram channel")
    trailing = [label_of(c) for c in tile.trailing.controls]
    assert trailing[-1] == "Link account", trailing
    assert "Export pack" in trailing and "Schedule" in trailing, trailing
    filled = [c for c in tile.trailing.controls if isinstance(c, ft.FilledTonalButton)]
    assert [label_of(c) for c in filled] == ["Link account"], "the filled control is not the primary path"


def test_narrow_screen_stacks_platform_actions_under_the_name(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=380)
    make_project(pg, monkeypatch)
    assert not [c for c in walk(pg.controls) if isinstance(c, ft.ListTile)]
    blocks = [c for c in walk(pg.controls) if isinstance(c, ft.Container)
              and "TikTok" in texts(SimpleNamespace(controls=[c]))
              and "Mastodon" not in texts(SimpleNamespace(controls=[c]))]
    assert blocks, "no per-platform block on the narrow layout"
    assert any(label_of(c) == "Export pack" for c in walk(blocks[0]))
    assert any(getattr(c, "value", None) == "TikTok" for c in walk(blocks[0]))


def test_schedule_ignores_bidi_marks_in_a_pasted_time(page, monkeypatch):
    make_project(page, monkeypatch)
    when = field(page, "Publish at")
    when.value = "\u200e 2030-01-02   09:30 \u200f"
    click(page, button(page, "Schedule"))
    _scheduled_when(scheduler.load())
    assert "\u200e" not in snack_text(page) and "2030-01-02 09:30" in snack_text(page)


def test_settings_keeps_model_choices(page, tmp_path):
    from gexocreator.core import config as cfg
    cfg.save_settings({"ui_lang": "en", "text_model": "gemini-3.5-flash", "tts_model": "gemini-3.8-flash-tts"})
    go(page, 3)                                   # re-read settings into the view
    assert field(page, "Text model (blank = auto)").value == "gemini-3.5-flash"
    assert field(page, "Voice model (blank = auto)").value == "gemini-3.8-flash-tts"
    field(page, "Text model (blank = auto)").value = "gemini-flash-latest"
    field(page, "Voice model (blank = auto)").value = ""
    click(page, button(page, "Save"))
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert saved["text_model"] == "gemini-flash-latest" and saved["tts_model"] == ""


def test_test_key_without_any_key_asks_for_one(page):
    go(page, 3)
    click(page, button(page, "Test key"))
    assert "Add your Gemini API key first." in snack_text(page)


def test_test_key_reports_how_many_models_work(page):
    from gexocreator.core import gemini
    seen = {}
    def fake(key, timeout=15):
        seen["key"] = key
        return ["gemini-a", "gemini-b", "gemini-c"]
    import types
    real = gemini.list_models
    gemini.list_models = fake
    try:
        go(page, 3)
        field(page, "Gemini API key").value = "k-abc"
        click(page, button(page, "Test key"))
        assert seen["key"] == "k-abc"
        assert "Key works: 3 models available" in snack_text(page)
    finally:
        gemini.list_models = real


def test_test_key_reports_a_rejected_key_in_plain_words(page):
    from gexocreator.core import gemini
    real = gemini.list_models
    def bad(key, timeout=15):
        raise gemini.GeminiError("HTTP 403: API key not valid")
    gemini.list_models = bad
    try:
        go(page, 3)
        field(page, "Gemini API key").value = "nope"
        click(page, button(page, "Test key"))
        assert "The Gemini API key was rejected" in snack_text(page)
    finally:
        gemini.list_models = real


def menu_items(pg):
    return [c for c in walk(pg.controls) if isinstance(c, ft.PopupMenuItem)]


def click_menu(pg, label):
    hits = [c for c in menu_items(pg) if label_of(c) == label]
    assert hits, f"no menu item {label!r}; saw {[label_of(c) for c in menu_items(pg)]}"
    hits[0].on_click(SimpleNamespace(control=hits[0]))


def test_dashboard_menu_offers_open_duplicate_and_delete(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 0)
    assert [label_of(c) for c in menu_items(page)] == ["Open folder", "Duplicate", "Delete"]


def test_duplicate_copies_the_project_under_a_new_id(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    go(page, 0)
    click_menu(page, "Duplicate")
    files = sorted((tmp_path / "projects").glob("*.json"))
    assert len(files) == 2
    copies = [Project.load(str(f)) for f in files]
    copy = next(c for c in copies if c.title.endswith("(copy)"))
    src = next(c for c in copies if not c.title.endswith("(copy)"))
    assert copy.id != src.id and copy.scenes and copy.video_path == ""
    assert "Copied" in snack_text(page)


def test_delete_asks_before_removing_anything(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    go(page, 0)                       # the app saves under the title, so the name is settled after this
    proj = next((tmp_path / "projects").glob("*.json"))
    (tmp_path / "projects" / (proj.stem + "_scene0.wav")).write_bytes(b"x")
    (tmp_path / "projects" / (proj.stem + "_export")).mkdir()
    click_menu(page, "Delete")
    assert proj.exists(), "delete must not happen before the user confirms"
    assert "Delete this project and its files?" in snack_text(page)
    dlg = page.dialogs[-1]
    click(page, button(SimpleNamespace(controls=[dlg]), "Delete"))
    assert not proj.exists() and not (tmp_path / "projects" / (proj.stem + ".mp4")).exists()
    assert not (tmp_path / "projects" / (proj.stem + "_scene0.wav")).exists()
    assert not (tmp_path / "projects" / (proj.stem + "_export")).exists()
    assert has_text(page, "No projects yet") and "Project deleted" in snack_text(page)


def test_cancel_keeps_the_project(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    proj = next((tmp_path / "projects").glob("*.json"))
    go(page, 0)
    click_menu(page, "Delete")
    dlg = page.dialogs[-1]
    click(page, button(SimpleNamespace(controls=[dlg]), "Cancel"))
    assert proj.exists() and has_text(page, "Fake title")


def test_open_folder_from_the_dashboard(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    calls = []
    monkeypatch.setattr(app, "subprocess", SimpleNamespace(
        TimeoutExpired=Exception, Popen=lambda args: calls.append(args),
        run=lambda args, **kw: (calls.append(args) if args[0] == "xdg-open" else None, SimpleNamespace(returncode=0))[1]))
    go(page, 0)
    click_menu(page, "Open folder")
    assert calls and calls[0][0] == "xdg-open" and calls[0][1] == str(tmp_path / "projects")


def test_new_project_sends_scene_count_and_tone(page, monkeypatch, tmp_path):
    seen = {}

    def run_all(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        seen.update(n=n_scenes, tone=p.tone, idea=p.idea, demo=demo)
        p.title = "Made"; p.stage = "video"
        p.video_path = os.path.join(workdir, p.id + ".mp4")
        os.makedirs(workdir, exist_ok=True); open(p.video_path, "wb").write(b"x")
        p.save(os.path.join(workdir, p.id + ".json"))
        return p
    monkeypatch.setattr(app, "run_all", run_all)

    go(page, 1)
    field(page, "Your idea").value = "sleep tips"
    field(page, "Scenes").value = "3"
    field(page, "Tone").value = "energetic"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert seen == {"n": 3, "tone": "energetic", "idea": "sleep tips", "demo": True}


def test_remote_render_receives_the_scene_count(page, monkeypatch):
    from gexocreator.server import client as hostclient
    go(page, 3)
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    click(page, button(page, "Save"))
    seen = {}

    def fake(base, idea, out_path, token=None, lang="en", aspect="16:9", scenes=5, demo=False,
             progress=None, poll=1.0, max_wait=1800, project_out=None):
        seen["scenes"] = scenes
        open(out_path, "wb").write(b"x")
        Project(idea=idea, title="Remote", stage="video").save(project_out)
        return out_path
    monkeypatch.setattr(hostclient, "render_remote", fake)

    go(page, 1)
    field(page, "Your idea").value = "remote idea"
    field(page, "Scenes").value = "7"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert seen["scenes"] == 7


def test_damaged_project_file_is_listed_and_can_be_deleted(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    broken = tmp_path / "projects" / "broken.json"
    broken.write_text("{not json")
    go(page, 0)
    assert has_text(page, "Unreadable project")
    assert has_text(page, "broken.json")
    click(page, by_tooltip(page, "Delete"))
    assert not broken.exists()
    assert has_text(page, "Fake title"), "the healthy project must still be listed"


def test_editor_adds_a_scene_and_keeps_the_edits_on_screen(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    field(page, "Scene 1").value = "Edited before add"
    click(page, button(page, "Add scene"))
    saved = _only(tmp_path)
    assert len(saved.scenes) == 3
    assert saved.scenes[0].title == "Edited before add"
    assert saved.scenes[2].title == "Scene 3"
    assert field(page, "Scene 3").value.strip("\u2068\u2069") == "Scene 3"   # the new scene is on screen


def test_editor_deletes_a_scene_only_after_confirming(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    click(page, by_tooltip(page, "Delete scene"))
    assert len(_only(tmp_path).scenes) == 2, "no delete before confirming"
    assert "Remove this scene from the video?" in snack_text(page)
    dlg = page.dialogs[-1]
    click(page, button(SimpleNamespace(controls=[dlg]), "Delete"))
    assert len(_only(tmp_path).scenes) == 1


def test_editor_will_not_delete_the_last_scene(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    click(page, by_tooltip(page, "Delete scene"))
    click(page, button(SimpleNamespace(controls=[page.dialogs[-1]]), "Delete"))
    # the rule is in the handler, not in the widget: the button stays live and the tap explains itself
    btns = [c for c in walk(page.controls) if getattr(c, "tooltip", None) == "Delete scene"]
    assert len(btns) == 1 and btns[0].disabled is False, "the last scene's delete button is dead, so the rule has no voice"
    dialogs_before = len(page.dialogs)
    click(page, by_tooltip(page, "Delete scene"))
    assert "Keep at least one scene." in snack_text(page), (
        "deleting the last scene said nothing: " + snack_text(page))
    assert len(page.dialogs) == dialogs_before, "the last scene's delete opened a confirmation for a delete it will refuse"
    assert len(_only(tmp_path).scenes) == 1, "the handler deleted the only scene in the project"


def test_dashboard_lists_scheduled_posts_and_cancels_them(page, monkeypatch):
    make_project(page, monkeypatch)
    field(page, "Publish at").value = "2030-01-02 09:30"
    click(page, button(page, "Schedule"))              # first row is the Telegram channel
    go(page, 0)
    assert has_text(page, "Scheduled")
    assert has_text(page, "Fake title") and has_text(page, "Telegram channel")
    assert has_text(page, "2030-01-02 09:30")
    click(page, by_tooltip(page, "Cancel"))
    assert scheduler.load() == []
    assert not has_text(page, "Scheduled")
    assert "Canceled" in snack_text(page)


def test_no_queue_section_when_nothing_is_scheduled(page):
    assert not has_text(page, "Scheduled")


def test_caption_can_be_edited_and_is_saved(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    field(page, "Post caption").value = "Edited caption #sleep"
    click(page, button(page, "Save"))
    assert _only(tmp_path).caption_text == "Edited caption #sleep"
    assert "Done" in snack_text(page)


def test_edited_caption_reaches_the_export_pack(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    field(page, "Post caption").value = "Export me #sleep"
    click(page, button(page, "Save"))
    row = next(c for c in walk(page.controls) if isinstance(c, ft.ListTile) and label_of(c) == "TikTok")
    click(page, button(SimpleNamespace(controls=[row]), "Export pack"))
    pack = next((tmp_path / "projects").glob("*_export/tiktok"))
    assert "Export me #sleep" in (pack / "caption.txt").read_text()


def test_text_direction_follows_the_first_letter():
    assert app.text_rtl("5 tips for better sleep", True) is False
    assert app.text_rtl("5 نصائح للنوم", True) is True
    assert app.text_rtl("٣ نصائح", True) is True
    assert app.text_rtl("Sleep better", True) is False
    assert app.text_rtl("", True) is True
    assert app.text_rtl("", False) is False


def switch_to_arabic(pg):
    go(pg, 3)
    field(pg, "App language").value = "ar"
    click(pg, button(pg, "Save"))


def test_latin_title_keeps_its_order_in_the_arabic_ui(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch, title="5 tips for better sleep")
    switch_to_arabic(pg)
    go(pg, 0)
    title = next(c for c in walk(pg.controls) if isinstance(c, ft.Text) and "5 tips for better sleep" in str(c.value))
    assert title.value.startswith("\u2066") and title.value.endswith("\u2069"), \
        "a Latin title must be bidi-isolated inside the Arabic UI, or a leading digit drags it to the end"
    assert title.text_align == ft.TextAlign.RIGHT, "still right-aligned inside the RTL layout"


def test_arabic_title_stays_rtl_in_the_arabic_ui(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch, title="5 نصائح للنوم العميق")
    switch_to_arabic(pg)
    go(pg, 0)
    title = next(c for c in walk(pg.controls) if isinstance(c, ft.Text) and "5 نصائح للنوم العميق" in str(c.value))
    assert "\u2066" not in title.value and "\u2067" not in title.value, "Arabic text needs no LTR wrapping"
    assert title.rtl is True, "Arabic text must not be forced LTR"


def test_the_title_follows_its_own_language_and_the_caption_field_follows_the_ui(monkeypatch, tmp_path):
    """Two different rules, deliberately.

    A project's title is content: a Latin title is isolated so it reads in its own direction inside an Arabic
    screen. The caption *field* is a control on an Arabic screen, so it follows the interface - the floating
    label sits at the column's right edge and the text has to start there too. It used to follow the caption's
    own script, which put a Latin caption at the far left of a 760px box, an inch from its own label.
    """
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch, title="5 tips for better sleep", caption="English caption here")
    switch_to_arabic(pg)
    go(pg, 2)
    head = next(c for c in walk(pg.controls) if isinstance(c, ft.Text) and "5 tips for better sleep" in str(c.value))
    assert head.value.startswith("\u2066")
    assert field(pg, "نص المنشور").rtl is True
    assert all(f.rtl is True for f in when_fields(pg)), "both halves follow the Arabic interface"


def test_isolate_only_wraps_when_the_direction_differs():
    assert app.isolate("5 tips for better sleep", True) == "\u20665 tips for better sleep\u2069"
    assert app.isolate("5 نصائح للنوم", True) == "5 نصائح للنوم"
    assert app.isolate("5 نصائح للنوم", False) == "\u20675 نصائح للنوم\u2069"
    assert app.isolate("Sleep better", False) == "Sleep better"


def test_numbers_and_dates_read_left_to_right_in_both_uis():
    assert app.text_rtl("2026-12-05 20:00", True) is False
    assert app.isolate("2026-12-05 20:00", True) == "\u20662026-12-05 20:00\u2069"
    assert app.text_rtl("9:16", True) is False
    assert app.isolate("2026-12-05 20:00", False) == "2026-12-05 20:00"


def test_queue_row_keeps_its_date_and_project_order_in_the_arabic_ui(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch, title="5 tips for better sleep")
    field(pg, "Publish at").value = "2030-01-02 09:30"
    click(pg, button(pg, "Schedule"))
    switch_to_arabic(pg)
    go(pg, 2)
    fs = when_fields(pg)
    assert len(fs) == 2, "an Arabic screen asks for the date and the time in two fields"
    date_f, time_f = fs
    for f in fs:
        assert " " not in (f.value or ""), f"a half must be one run with no space in it: {f.value!r}"
    assert app.clean_when(f"{date_f.value} {time_f.value}") == f"{date_f.value} {time_f.value}", (
        "the two halves must combine into the canonical value unchanged")
    datetime.datetime.strptime(app.clean_when(when_value(pg)), "%Y-%m-%d %H:%M")
    go(pg, 0)
    when = next(c for c in walk(pg.controls) if isinstance(c, ft.Text) and "2030-01-02 09:30" in str(c.value))
    assert when.value == "\u20662030-01-02 09:30\u2069", "the RTL page must not swap the date round"
    sub = next(c for c in walk(pg.controls) if isinstance(c, ft.Text) and "en ·\u00a016:9" in str(c.value))
    assert "\u2066en ·\u00a016:9\u2069" in sub.value, "the language and ratio tail must keep its order"


def test_the_arabic_when_row_puts_the_date_on_the_right(monkeypatch, tmp_path):
    """Order for reading: this page reads right to left, so the first field in the row is the rightmost one.

    The date comes first and the time second, which puts the date on the right and the time to its left. A row
    that is not itself RTL would lay the first child on the left and read "time, date" - backwards in the other
    direction, which is why the row's own direction is asserted and not just the order of its children.
    """
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch)
    switch_to_arabic(pg)
    go(pg, 2)
    fs = when_fields(pg)
    assert len(fs) == 2, "an Arabic screen asks for the date and the time in two fields"
    row = next(c for c in walk(pg.controls) if isinstance(c, ft.Row) and fs[0] in list(c.controls))
    assert list(row.controls) == [fs[0], fs[1]], "the date field has to come first in the row"
    assert row.rtl is True, "without rtl the first field sits on the left and the date reads on the wrong side"
    assert fs[0].hint_text == "YYYY-MM-DD", fs[0].hint_text
    assert fs[1].hint_text == "HH:MM", fs[1].hint_text


def test_an_empty_time_with_a_filled_date_schedules_nothing(monkeypatch, tmp_path):
    """What an empty time means: not a time.

    The two halves are joined into the one stored value, so a date with no time does not parse. The app says
    the time is not valid and creates no item - a date alone is never stored, and no half-typed value reaches
    the scheduler in a malformed shape. The same holds for an empty date with a filled time.
    """
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch)
    switch_to_arabic(pg)
    go(pg, 2)
    date_f, time_f = when_fields(pg)
    date_f.value, time_f.value = "2030-01-02", ""
    click(pg, button(pg, "جدولة"))
    assert "وقت غير صالح" in snack_text(pg)
    assert scheduler.load() == [], "a date with no time must not be scheduled"

    date_f.value, time_f.value = "", "09:30"
    click(pg, button(pg, "جدولة"))
    assert "وقت غير صالح" in snack_text(pg)
    assert scheduler.load() == [], "a time with no date must not be scheduled"

    date_f.value, time_f.value = "2030-01-02", "09:30"
    click(pg, button(pg, "جدولة"))
    items = scheduler.load()
    assert len(items) == 1, items
    _scheduled_when(items)


def test_no_separator_dot_can_be_left_alone_at_the_end_of_a_line(page, monkeypatch):
    """A plain space on both sides of the dot let a 360px line end "Stage: Video ready · en ·" with the
    separator alone, which reads as a typo. Every dot the app joins strings with is followed by a no-break
    space, so a wrapped line ends with its last word and the next one starts with the dot."""
    make_project(page, monkeypatch)
    field(page, "Publish at").value = "2030-01-02 09:30"
    click(page, button(page, "Schedule"))
    go(page, 0)
    card = next(c for c in walk(page.controls) if isinstance(c, ft.Text) and "16:9" in str(c.value or ""))
    assert " · " not in card.value, card.value
    assert "\u00a0" in card.value, card.value

    bad = []
    for view in (0, 2):
        go(page, view)
        bad += [c.value for c in walk(page.controls)
                if isinstance(c, ft.Text) and isinstance(c.value, str) and " · " in c.value]
    assert not bad, f"these strings can still break after the dot: {bad}"


# ---------- error handling: every failure path says something the user can act on
def test_friendly_messages_cover_disk_and_missing_video():
    from gexocreator.core.errors import friendly
    assert "project folder" in friendly(PermissionError(13, "Permission denied"), "en")
    assert "المشروع" in friendly(PermissionError(13, "Permission denied"), "ar")
    assert "Render it first" in friendly(FileNotFoundError("no such file: out/abc.mp4"), "en")
    assert "Gemini" in friendly(Exception("HTTP 401 rejected"), "en")


def test_failed_export_reports_a_reason_instead_of_raising(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 2)
    def boom(*a, **kw):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(app.manager, "publish", boom)
    click(page, button(page, "Export pack"))
    assert "project folder" in snack_text(page)


def test_direct_post_failure_says_why(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 2)
    monkeypatch.setattr(app.manager, "publish",
                        lambda *a, **kw: {"status": "exported", "detail": "/tmp/x", "error": "HTTP 401 Unauthorized"})
    click(page, button(page, "Export pack"))
    msg = snack_text(page)
    assert "Exported" in msg and "rejected the login" in msg


def test_caption_save_failure_is_reported(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    go(page, 2)
    def boom(self, path):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Project, "save", boom)
    field(page, "Post caption").value = "new words"
    click(page, button(page, "Save"))
    assert "project folder" in snack_text(page)


def test_export_snack_mentions_a_platform_preference(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 2)
    monkeypatch.setattr(app.manager, "publish",
                        lambda *a, **kw: {"status": "exported", "detail": "/tmp/x", "error": "",
                                          "checks": [{"kind": "aspect", "aspect": "1:1", "ok": "9:16"}]})
    click(page, button(page, "Export pack"))
    msg = snack_text(page)
    assert "1:1" in msg and "9:16" in msg, msg


def test_export_warning_has_arabic_wording():
    from gexocreator.core.i18n import t
    assert "9:16" in t("ar", "warn_aspect").format(platform="TikTok", aspect="1:1", ok="9:16")
    assert "60" in t("ar", "warn_length").format(platform="Snapchat", seconds=75, max=60)


def test_export_keeps_the_platforms_own_words_when_it_is_not_about_login(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 2)
    monkeypatch.setattr(app.manager, "publish",
                        lambda *a, **kw: {"status": "exported", "detail": "/tmp/x",
                                          "error": "video larger than Bluesky 50 MB limit"})
    click(page, button(page, "Export pack"))
    msg = snack_text(page)
    assert "50 MB" in msg, msg


def test_interrupted_host_job_offers_to_send_again(page, monkeypatch):
    """When the host loses a job mid-render the app must show that state and offer a resubmit, and it
    must keep the idea text so sending it again costs one tap."""
    from gexocreator.server import client as hostclient
    go(page, 3)
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    click(page, button(page, "Save"))
    calls = {"n": 0}

    def fake(base, idea, out_path, *a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise hostclient.RemoteInterrupted("host restarted while this job was rendering")
        open(out_path, "wb").write(b"x")
        Project(idea=idea, title="After resend", stage="video").save(kw["project_out"])
        return out_path
    monkeypatch.setattr(hostclient, "render_remote", fake)

    go(page, 1)
    field(page, "Your idea").value = "interrupted idea"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert has_text(page, "The render host restarted"), texts(page)
    assert sum("The render host restarted" in x for x in texts(page)) == 1   # said once, not twice
    assert field(page, "Your idea").value == "interrupted idea"
    click(page, button(page, "Retry"))
    assert calls["n"] == 2 and has_text(page, "After resend"), texts(page)


def test_local_render_failure_offers_the_same_resubmit(page, monkeypatch, tmp_path):
    """A local render that fails must not be a dead end while the host path offers a retry: same
    banner, same button, idea kept."""
    calls = {"n": 0}

    def boom(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        calls["n"] += 1
        raise RuntimeError("ffmpeg exited with code 1")

    monkeypatch.setattr(app, "run_all", boom)
    go(page, 1)
    field(page, "Your idea").value = "local idea"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert has_text(page, "Something went wrong"), texts(page)
    assert field(page, "Your idea").value == "local idea"
    click(page, button(page, "Retry"))
    assert calls["n"] == 2


def test_publish_rerender_on_host_keeps_one_project(page, monkeypatch, tmp_path):
    """A re-render from the publish screen must land in the same project, not add a second entry."""
    from gexocreator.server import client as hostclient
    make_project(page, monkeypatch)
    files = [f for f in os.listdir(app.OUT) if f.endswith(".json")]
    assert len(files) == 1
    pid = files[0][:-5]
    go(page, 3)
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    click(page, button(page, "Save"))
    go(page, 2)

    sent = {}

    def fake(base, idea, out_path, *a, **kw):
        sent.update(kw)
        open(out_path, "wb").write(b"x")
        Project(idea=idea, title="Host title", stage="video").save(kw["project_out"])
        return out_path
    monkeypatch.setattr(hostclient, "render_remote", fake)
    click(page, button(page, "Re-render on host"))
    assert sent["project"] is not None and len(sent["project"].scenes) == 2   # exact scenes, not a re-script
    files = [f for f in os.listdir(app.OUT) if f.endswith(".json")]
    assert files == ["Host-title.json"], files        # one project, named from the title it came back with
    again = Project.load(os.path.join(app.OUT, "Host-title.json"))
    assert again.id == pid and again.title == "Host title" and again.video_path.endswith(".mp4")


def test_publish_when_field_carries_the_format_as_a_hint(page, monkeypatch):
    """The format belongs in the hint, not the label: a label that reads "Publish at (YYYY-MM-DD HH:MM)"
    above a filled field looks like a form nobody finished."""
    make_project(page, monkeypatch)
    when = field(page, "Publish at")
    assert "YYYY-MM-DD HH:MM" in (when.hint_text or "")
    assert "YYYY" not in when.label


def test_projects_list_shows_a_poster_frame(tmp_path, monkeypatch):
    """The list should show a frame from the video instead of a generic icon, cached next to the project."""
    import subprocess
    v = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x336699:s=160x90:d=2",
                    "-pix_fmt", "yuv420p", str(v)], check=True)
    monkeypatch.setattr(app, "OUT", str(tmp_path))
    src = app.poster_src(Project(id="poster1", title="Poster one", video_path=str(v)))
    assert src.startswith("data:image/jpeg;base64,") and len(src) > 200
    assert (tmp_path / "Poster-one.poster.jpg").exists(), "the poster is named from the title too"
    assert app.poster_src(Project(id="none", video_path="")) == ""


# ---------- no silent caption cut: the publish row says it before the user posts
def tooltips(page):
    """The sentences carried by rows as tooltips: the row keeps two lines, so a warning about the row is a
    marker on its status line and the sentence lives on the tooltip."""
    return [c.tooltip for c in walk(page.controls) if getattr(c, "tooltip", None)]


def test_publish_row_warns_before_a_platform_cuts_the_caption(page, monkeypatch):
    make_project(page, monkeypatch, caption="x" * 400)
    go(page, 2)
    assert any("caption is longer than 280 characters" in t for t in tooltips(page)), tooltips(page)
    # the marker, not a third line: a row carrying a warning is still the same height as one that is not
    assert any("\u26a0" in t for t in texts(page)), texts(page)


def test_the_caption_screen_says_which_platforms_will_cut_it(page, monkeypatch):
    """The row's marker is a pointer, and a tooltip is a hover - neither is a home for the sentence on a
    phone. The screen that holds the caption box is where the caption gets fixed, so the numbers are on it,
    in the same words as the publish result line."""
    make_project(page, monkeypatch, caption="x" * 400)
    go(page, 2)
    assert any("caption is longer than" in t and "\u26a0" in t for t in texts(page)), texts(page)


def test_publish_row_stays_quiet_when_the_caption_fits(page, monkeypatch):
    make_project(page, monkeypatch, caption="short caption")
    go(page, 2)
    assert not any("longer than" in s for s in texts(page))
    assert not any("longer than" in t for t in tooltips(page)), tooltips(page)
    assert not any("\u26a0" in s for s in texts(page)), texts(page)


def test_the_caption_cut_warning_speaks_arabic(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch, caption="x" * 400)
    switch_to_arabic(pg)
    go(pg, 2)
    assert any("نص المنشور أطول من 280" in t for t in tooltips(pg)), tooltips(pg)


def test_a_single_dropped_hashtag_reads_as_one(page, monkeypatch):
    make_project(page, monkeypatch, caption="x" * 246)
    go(page, 2)
    assert any("1 hashtag dropped to fit 250 characters" in t for t in tooltips(page)), tooltips(page)


# ---------- aspect variants offered on the row, kept under the project
def clickable_labels(page):
    return [label_of(c) for c in walk(page.controls) if hasattr(c, "on_click")]


def fake_variant(monkeypatch):
    def render_variant(p, aspect, workdir, progress=None):
        out = os.path.join(workdir, f"{p.id}.{aspect.replace(':', 'x')}.mp4")
        open(out, "wb").write(b"v")
        return out
    monkeypatch.setattr(app, "render_variant", render_variant)


def test_the_row_offers_a_render_only_where_the_aspect_does_not_fit(page, monkeypatch):
    make_project(page, monkeypatch)                      # 16:9
    go(page, 2)
    assert "Render 9:16 for TikTok" in clickable_labels(page)
    assert not [x for x in clickable_labels(page) if x.startswith("Render ") and "for X" in x], \
        "X takes 16:9, so it needs no button"


def test_rendering_a_variant_keeps_one_project_and_clears_the_warning(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    go(page, 2)
    fake_variant(monkeypatch)
    click(page, button(page, "Render 9:16 for TikTok"))
    f = next((tmp_path / "projects").glob("*.json"))
    proj = json.loads(f.read_text())
    assert list(proj["variants"]) == ["9:16"] and proj["variants"]["9:16"].endswith(".9x16.mp4")
    assert proj["aspect"] == "16:9", "the project keeps its own shape"
    assert has_text(page, "Extra renders: 9:16")
    assert "Render 9:16 for TikTok" not in clickable_labels(page), "the warning and its button are gone"
    assert len(list((tmp_path / "projects").glob("*.json"))) == 1, "still one project"


def test_the_variant_button_speaks_arabic(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch)
    switch_to_arabic(pg)
    go(pg, 2)
    # the platform name is Arabic too: this assertion used to pin the English brand inside an Arabic sentence,
    # so a test named "speaks arabic" was keeping a Latin word on the screen.
    assert "تصيير 9:16 لـ تيك توك" in clickable_labels(pg), clickable_labels(pg)


# ---------- the editor: reorder, palette, transition, and a rebuild that reuses the voice cache
def open_editor(pg):
    click(pg, button(pg, "Edit scenes"))


def test_editor_reorders_scenes_and_saves_the_order(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    open_editor(page)
    field(page, "Scene 1").value = "First"
    field(page, "Scene 2").value = "Second"
    ups = [c for c in walk(page.controls) if getattr(c, "tooltip", None) == "Move up"]
    click(page, ups[1])                      # the second scene moves above the first
    saved = _only(tmp_path)
    assert [s.title for s in saved.scenes] == ["Second", "First"]


def test_editor_saves_a_scene_palette_and_transition(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    open_editor(page)
    pals = [c for c in walk(page.controls) if isinstance(c, ft.Dropdown) and c.label == "Palette"]
    trans = [c for c in walk(page.controls) if isinstance(c, ft.Dropdown) and c.label == "Transition"]
    assert len(pals) == 2 and len(trans) == 2
    pals[0].value = "3"
    trans[0].value = "zoom"
    click(page, button(page, "Save"))
    saved = _only(tmp_path)
    assert saved.scenes[0].style == 3 and saved.scenes[0].transition == "zoom"
    assert saved.scenes[1].style != 3 or saved.scenes[1].transition != "zoom"


def test_editor_rebuild_reuses_the_voice_cache(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    open_editor(page)
    from gexocreator.core import pipeline
    seen = {}
    monkeypatch.setattr(pipeline, "get_backend", lambda demo=False, on_fallback=None: object())
    def voice(p, b, wd, prog=None, cache_dir=""):
        seen["cache"] = cache_dir
        return p
    monkeypatch.setattr(pipeline, "stage_voice", voice)
    def fake_video(p, wd, prog=None):
        p.video_path = os.path.join(wd, p.id + ".mp4")
        open(p.video_path, "wb").write(b"x")
        return p
    monkeypatch.setattr(pipeline, "stage_video", fake_video)
    click(page, button(page, "Re-render"))
    assert seen["cache"] == os.path.join(app.OUT, "voice-cache")


def test_the_editor_speaks_arabic(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch)
    switch_to_arabic(pg)
    go(pg, 2)
    click(pg, button(pg, "تعديل المشاهد"))
    labels = [getattr(c, "label", None) for c in walk(pg.controls) if isinstance(c, ft.Dropdown)]
    assert "لوحة الألوان" in labels and "الانتقال" in labels, labels
    assert by_tooltip(pg, "تحريك لأعلى")


# ---------- editor polish: no clipped label, undo instead of a dead end, bidi-safe narration
def test_the_first_scene_label_is_not_clipped_by_the_scroll_edge(page, monkeypatch):
    make_project(page, monkeypatch)
    click(page, button(page, "Edit scenes"))
    spacers = [c for c in walk(page.controls) if isinstance(c, ft.Container) and c.height == 18 and not c.content]
    assert spacers, "the scrolling editor needs a top spacer or the first scene label is cut in half"


def _scene_state(p):
    return [(s.title, s.narration, tuple(s.bullets), s.style, s.transition) for s in p.scenes]


def test_deleting_a_scene_can_be_undone(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    before = _scene_state(_only(tmp_path))
    click(page, by_tooltip(page, "Delete scene"))
    click(page, button(SimpleNamespace(controls=[page.dialogs[-1]]), "Delete"))
    assert len(_only(tmp_path).scenes) == 1
    assert has_text(page, "S0 deleted"), "the bar names the scene it took away, not just 'Scene deleted'"
    click(page, button(page, "Undo"))
    after = _scene_state(_only(tmp_path))
    assert after == before, "undo restores the scene with its palette, transition, bullets and audio"
    assert not has_text(page, "S0 deleted"), "the undo bar goes away once it is used"


def test_two_deletes_can_be_undone_in_reverse_order(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    path = next((tmp_path / "projects").glob("*.json"))
    seeded = _only(tmp_path)
    seeded.scenes.append(Scene(title="S2", narration="N2", bullets=["c"]))
    seeded.save(str(path))
    go(page, 0)
    click(page, button(page, "Fake title"))
    click(page, button(page, "Edit scenes"))
    before = _scene_state(_only(tmp_path))
    assert [s[0] for s in before] == ["S0", "S1", "S2"]
    for _ in range(2):
        click(page, by_tooltip(page, "Delete scene"))
        click(page, button(SimpleNamespace(controls=[page.dialogs[-1]]), "Delete"))
    assert [s.title for s in _only(tmp_path).scenes] == ["S2"]
    assert has_text(page, "S1 deleted"), "the bar names the second scene that went"
    click(page, button(page, "Undo"))
    assert [s.title for s in _only(tmp_path).scenes] == ["S1", "S2"], "the newest delete comes back first"
    click(page, button(page, "Undo"))
    assert _scene_state(_only(tmp_path)) == before, "the older delete comes back second, into its old index"
    assert not has_text(page, "deleted"), "the stack is empty, so the bar is gone"


def test_the_undo_bar_names_the_scene_in_arabic():
    from gexocreator.core.i18n import t
    msg = t("ar", "scene_deleted_named").format(name="Beta")
    assert "Beta" in msg and "تراجع" not in msg, "the Undo word belongs to the button, not the message"


def test_a_snackbar_sits_above_the_navigation_bar(page):
    go(page, 3)                       # Settings, then Save: a confirmation the nav bar would swallow
    click(page, button(page, "Save"))
    assert page.overlay, "the confirmation is not in the page's overlay"
    d = page.overlay[-1]
    assert isinstance(d, ft.Container), f"the confirmation is a {type(d).__name__}, not a painted container"
    assert d.on_click is not None, "a bar that does not absorb a tap lets it through to what it covers"
    bottom = getattr(d, "bottom", 0) or 0
    assert bottom >= 60, f"a confirmation on the bottom edge covers the nav icons (bottom={bottom})"
    left = getattr(d, "left", 0) or 0
    right = getattr(d, "right", 0) or 0
    assert left == right, f"the bar is not centred: left={left} right={right}"
    assert page.width - left - right == 560, (
        f"the bar is {page.width - left - right}px wide in a {page.width}px window, not the 560 cap")


def test_reordering_can_be_undone(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    click(page, button(page, "Edit scenes"))
    before = [s.title for s in _only(tmp_path).scenes]
    ups = [c for c in walk(page.controls) if getattr(c, "tooltip", None) == "Move up"]
    click(page, ups[1])
    assert [s.title for s in _only(tmp_path).scenes] != before
    assert has_text(page, "Scenes reordered")
    click(page, button(page, "Undo"))
    assert [s.title for s in _only(tmp_path).scenes] == before


def test_english_narration_keeps_its_full_stop_in_the_arabic_editor(monkeypatch, tmp_path):
    pg = build(monkeypatch, tmp_path, width=390)
    make_project(pg, monkeypatch)
    switch_to_arabic(pg)
    go(pg, 2)
    click(pg, button(pg, "تعديل المشاهد"))
    nn = field(pg, "التعليق الصوتي")
    assert nn.value.startswith("\u2068") and nn.value.endswith("\u2069"), "the value needs first-strong isolates"
    click(pg, button(pg, "حفظ"))
    saved = next((tmp_path / "projects").glob("*.json")).read_text()
    assert "\u2068" not in saved and "\u2069" not in saved, "the isolates must never reach the project file"


# ---------- failure modes: a plain message, a retry that resumes, a run that survives a restart
def _switch(page):
    return next(c for c in walk(page.controls) if isinstance(c, ft.Switch) and "Demo" in str(c.label))


def test_a_missing_key_says_so_instead_of_starting_a_fake_run(page, monkeypatch):
    called = []
    monkeypatch.setattr(app, "run_all", lambda *a, **k: called.append(a))
    go(page, 1)
    field(page, "Your idea").value = "no key idea"
    _switch(page).value = False                     # real run, but there is no key on this device
    click(page, button(page, "Generate video"))
    assert called == [], "a run must never start on the stand-in backend without being asked"
    assert has_text(page, "No Gemini API key yet"), texts(page)
    button(page, "Retry")                          # a way out, not a dead end
    # وزر الإعدادات الذي كان على البطاقة أُزيل: كان يفتح نفس الشاشة التي يفتحها الشريط، فلا سياق معه.
    # والجملة هي التي تسمّيها، فوجودها في النص هو ما يُقاس هنا.
    assert any("Settings" in x for x in texts(page)), texts(page)


def test_retry_after_a_failure_resumes_the_same_project(page, monkeypatch, tmp_path):
    seen = []

    def flaky(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        seen.append(p.id)
        if len(seen) == 1:
            p.stage = "script"
            p.save(os.path.join(workdir, p.id + ".json"))
            raise RuntimeError("HTTP 429: quota")
        p.stage = "video"; p.video_path = os.path.join(workdir, p.id + ".mp4")
        open(p.video_path, "wb").write(b"x")
        p.save(os.path.join(workdir, p.id + ".json"))
        return p

    monkeypatch.setattr(app, "run_all", flaky)
    go(page, 1)
    field(page, "Your idea").value = "retry idea"
    _switch(page).value = True
    click(page, button(page, "Generate video"))
    assert has_text(page, "daily quota looks used up"), texts(page)
    click(page, button(page, "Retry"))
    assert len(seen) == 2 and seen[0] == seen[1], "retry carries on with the same project, not a new one"


def test_a_project_that_stopped_before_its_video_offers_continue(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    path = next((tmp_path / "projects").glob("*.json"))
    stopped = _only(tmp_path)
    stopped.stage = "script"
    stopped.save(str(path))
    go(page, 0)
    click(page, button(page, "Fake title"))        # open it: the card sits at the top of the project
    assert has_text(page, "stopped before its video"), texts(page)

    ran = []

    def done(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        ran.append(p.id)
        p.stage = "video"; p.video_path = os.path.join(workdir, p.id + ".mp4")
        open(p.video_path, "wb").write(b"x")
        p.save(os.path.join(workdir, p.id + ".json"))
        return p

    monkeypatch.setattr(app, "run_all", done)
    click(page, button(page, "Continue"))
    assert ran == [stopped.id], "Continue finishes that project instead of starting another"
    assert has_text(page, "Fake title")


def test_a_finished_project_has_no_continue_button(page, monkeypatch):
    make_project(page, monkeypatch)
    go(page, 0)
    click(page, button(page, "Fake title"))
    labels = [label_of(c) for c in walk(page.controls) if hasattr(c, "on_click")]
    assert "Continue" not in labels, labels
    assert not has_text(page, "stopped before its video")


def test_the_demo_switch_keeps_the_state_the_message_talks_about(page, monkeypatch):
    """The no-key card tells him to turn Demo on, so the toggle must not snap back on under it."""
    monkeypatch.setattr(app, "run_all", lambda *a, **k: None)
    go(page, 1)
    field(page, "Your idea").value = "no key"
    _switch(page).value = False
    _switch(page).on_change(SimpleNamespace(control=SimpleNamespace(value=False)))
    click(page, button(page, "Generate video"))
    assert has_text(page, "No Gemini API key yet"), texts(page)
    assert _switch(page).value is False, "the toggle went back on while the card said to turn it on"


def test_a_stand_in_render_is_labelled_on_the_project_screen(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    path = next((tmp_path / "projects").glob("*.json"))
    p = _only(tmp_path)
    p.backend = "stand-in"
    p.save(str(path))
    go(page, 0)
    assert has_text(page, "Stand-in render"), "the list row says it too"
    click(page, button(page, "Fake title"))
    assert has_text(page, "placeholders, not real output"), texts(page)


def test_a_real_render_carries_no_stand_in_label(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    path = next((tmp_path / "projects").glob("*.json"))
    p = _only(tmp_path)
    p.backend = "gemini"
    p.save(str(path))
    go(page, 0)
    assert not has_text(page, "Stand-in render")
    click(page, button(page, "Fake title"))
    assert not has_text(page, "placeholders, not real output"), texts(page)


def test_test_key_lists_the_models_that_key_can_use(page, monkeypatch):
    from gexocreator.core import gemini
    monkeypatch.setattr(gemini, "list_models",
                        lambda k, timeout=15: ["gemini-3.5-flash", "gemini-3.8-flash-tts", "embedding-001"])
    go(page, 3)
    field(page, "Gemini API key").value = "a-key"          # Test key uses what is typed, or what is saved
    click(page, button(page, "Test key"))
    assert has_text(page, "Text models this key can use: gemini-3.5-flash"), texts(page)
    assert has_text(page, "Voice models this key can use: gemini-3.8-flash-tts"), texts(page)
    assert not has_text(page, "embedding-001"), "a model the app cannot use must not be offered"


def test_new_project_hands_hook_and_music_choices_to_the_pipeline(page, monkeypatch):
    seen = {}
    def run_all(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        seen.update(hook=p.hook_first, music=p.music, vol=p.music_volume)
        raise RuntimeError("stop here")
    monkeypatch.setattr(app, "run_all", run_all)
    go(page, 1)
    field(page, "Your idea").value = "x"
    hook = next(c for c in walk(page.controls) if isinstance(c, ft.Switch) and "Hook" in str(c.label))
    assert hook.value is True, "hook-first should start on"
    music = next(c for c in walk(page.controls) if isinstance(c, ft.Dropdown) and c.label == "Music")
    vol = next(c for c in walk(page.controls) if isinstance(c, ft.Dropdown) and c.label == "Music volume")
    hook.value, music.value, vol.value = False, "upbeat", "1.6"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    import time; time.sleep(1.0)
    assert seen == {"hook": False, "music": "upbeat", "vol": 1.6}, seen


def test_editor_saves_a_scene_pause_and_old_values_snap_to_an_option(page, monkeypatch, tmp_path):
    make_project(page, monkeypatch)
    pid = next((tmp_path / "projects").glob("*.json")).stem
    open_editor(page)
    pz = [c for c in walk(page.controls) if isinstance(c, ft.Dropdown) and c.label == "Pause after scene"]
    assert len(pz) == 2 and all(c.value == "0" for c in pz), [c.value for c in pz]
    pz[1].value = "2"
    click(page, button(page, "Save"))
    saved = _only(tmp_path)
    assert (saved.scenes[0].pause, saved.scenes[1].pause) == (0.0, 2.0)


def test_a_spent_daily_quota_offers_a_whole_project_switch_with_its_cost(page, monkeypatch, tmp_path):
    """The free tier allows ten requests a day on the newest voice. A twelve-line project that hits it must
    not be offered a switch that is a second wall: the card says how many requests the switch needs and
    what the other model's own refusal said its cap is, and only then offers the button."""
    from gexocreator.core import gemini
    seen = []

    def blocked(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        seen.append(p.voice_model)
        if len(seen) > 1:                       # the switched model answers
            p.stage = "video"; p.video_path = os.path.join(workdir, "v.mp4")
            open(p.video_path, "wb").write(b"x")
            naming.save_project(p, workdir)
            return p
        p.voice_model = "gemini-3.8-flash-tts"
        p.scenes = [Scene(narration=f"line {i}") for i in range(12)]
        p.stage = "script"
        naming.save_project(p, workdir)
        raise gemini.QuotaError("HTTP 429: limit: 10, model: gemini-3.8-flash-tts", 1550.0,
                                limit=10, model="gemini-3.8-flash-tts", per_day=True)

    # The reset time is rendered on the machine's own clock, so this test must not carry one machine's
    # zone inside it. It used to read `assert "10:00" in t`, which is Cairo in December, and it went
    # red on the CI runner, which is UTC and therefore says 08:00 - the app was right in both places and
    # the test was measuring the runner. The conversion is pinned in tests/test_errors.py against fixed
    # instants and zones; the question here is whether the card carries that sentence at all.
    from gexocreator.core import errors as _errors
    monkeypatch.setattr(_errors, "reset_local", lambda lang="en": "10:00 tomorrow")

    monkeypatch.setattr(app, "run_all", blocked)
    go(page, 1)
    field(page, "Your idea").value = "switch idea"
    _switch(page).value = True
    click(page, button(page, "Generate video"))

    # The target is the other name in the chain, read from the chain: the offer used to be pinned to
    # gemini-3.1-flash-tts-preview here, and when that name left the chain for its 2026-12-18 shutdown
    # date this test was measuring a constant instead of the offer.
    from gexocreator.core.gemini import TTS_FALLBACKS
    other = TTS_FALLBACKS[1]

    t = " ".join(texts(page))
    assert "12 requests" in t, t                      # what the switch costs, in requests
    assert other in t, t                              # which model it would move to
    assert "comes back at 10:00 tomorrow" in t, t     # and when the daily allowance comes back
    assert "1550" not in t, t                         # a wait in seconds is not a time a person can use
    # the other voice has never refused here, so its cap is unknown and the card says so
    assert "not published" in t, t
    click(page, button(page, "Switch voice model"))
    assert len(seen) == 2, "the switch starts the run again instead of only changing a setting"
    assert seen[1] == other, f"the re-run still used {seen[1]}"
    assert _only(tmp_path).voice_model == other, "the switch is written to the project"


def test_a_fallback_is_said_on_screen_while_it_happens(page, monkeypatch, tmp_path):
    """The user watches the swap instead of learning about it afterwards: which model was refused, and
    which one is being tried. The tree is read inside the fake run, because that is the moment that
    matters - a line written after the run is the after-the-fact notice this replaces."""
    seen = []

    def fake_run(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        assert on_fallback is not None, "the run never gave the screen a way to say a model was swapped"
        on_fallback("gemini-3.8-flash", "HTTP 503: This model is currently experiencing high demand.",
                    "gemini-3.6-flash")
        seen.append(" ".join(texts(page)))
        p.stage = "video"
        os.makedirs(workdir, exist_ok=True)
        p.video_path = os.path.join(workdir, "v.mp4")
        open(p.video_path, "wb").write(b"x")
        return p

    monkeypatch.setattr(app, "run_all", fake_run)
    go(page, 1)
    field(page, "Your idea").value = "fallback idea"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    assert seen, "the run never happened"
    t = seen[0]
    assert "gemini-3.8-flash" in t and "gemini-3.6-flash" in t, t
    assert "busy right now" in t, t          # the reason; the Arabic wording is pinned in test_errors


def test_scheduling_on_a_row_with_no_account_promises_a_reminder(page, monkeypatch):
    """Telegram is unlinked here, so at that time the app can only export the pack. Saying "Scheduled" is a
    promise to post that it cannot keep."""
    make_project(page, monkeypatch)
    go(page, 2)
    click(page, button(page, "Schedule"))
    said = snack_text(page)
    assert "reminder to export and post by hand" in said, said
    assert "Scheduled" not in said, said


def test_the_queue_row_says_a_post_once_the_account_is_linked(page, monkeypatch):
    """The row is read at a moment. If he links the account after scheduling, the due time posts, so a row
    still saying "reminder to export and post by hand" would promise an export that will not happen. What
    he was told when he pressed the button stays on the record as `promised`."""
    make_project(page, monkeypatch)
    field(page, "Publish at").value = "2030-01-02 09:30"
    click(page, button(page, "Schedule"))
    go(page, 0)
    assert "reminder" in texts(page), texts(page)
    assert "reminder to export and post by hand" not in texts(page), (
        "the row carries the snackbar's whole sentence, which does not fit beside a date at 360px")
    assert scheduler.load()[0]["promised"] == "remind"

    # what decides the row is whether a post will be ATTEMPTED, not whether the token was verified: an
    # unverified token is still tried, and the row must promise what will really happen
    monkeypatch.setattr(manager, "can_attempt", lambda pid: True)      # credentials in place before the time came
    go(page, 2); go(page, 0)
    assert "post" in texts(page), texts(page)
    assert "reminder" not in texts(page)
    assert scheduler.load()[0]["promised"] == "remind", "the record still says what he was told"


def _gone_card(page, monkeypatch, model, scenes=3):
    """A run that stops because the model it was recorded with is gone, as the pipeline raises it."""
    from gexocreator.core import gemini

    def blocked(p, workdir, demo=False, progress=None, n_scenes=5, on_fallback=None):
        p.voice_model = model
        p.scenes = [Scene(narration=f"line {i}") for i in range(scenes)]
        p.stage = "script"
        naming.save_project(p, workdir)
        raise gemini.ModelGone('HTTP 404: {"error":{"code":404,"message":"models/%s is not found for API '
                               'version v1beta"}}' % model, model=model)

    monkeypatch.setattr(app, "run_all", blocked)
    go(page, 1)
    field(page, "Your idea").value = "gone idea"
    demo_on(page)          # a stand-in run is what this test is about (2026-12-17)
    click(page, button(page, "Generate video"))
    return " ".join(texts(page)), [label_of(c) for c in walk(page.controls) if hasattr(c, "on_click")]


def test_a_retired_voice_card_has_no_retry_and_leads_with_the_switch(page, monkeypatch, tmp_path):
    """Retry on this card re-runs the project, pins the same retired voice and gets the same 404: it was
    measured failing twice, so it comes off rather than being disabled - a disabled Retry still says the
    thing is retryable. What is left is the switch, which is the only action that resolves the state."""
    t, labels = _gone_card(page, monkeypatch, "gemini-2.5-flash-preview-tts")
    assert "no longer available" in t.lower(), t
    assert "gemini-2.5-flash-preview-tts" not in t, t        # one id, one place: the offer line below
    assert "Retry" not in labels, labels
    assert "Switch voice model" in labels, labels
    card = [x for x in labels if x in ("Retry", "Switch voice model", "Settings")]
    assert card[0] == "Switch voice model", card


def test_a_retired_text_model_card_points_at_settings_and_offers_nothing_it_cannot_do(page, monkeypatch, tmp_path):
    """No voice to re-record means no switch. The sentence names the model, and the screen whose button was
    once on the card is named in that sentence - the card itself carries no second door to it."""
    t, labels = _gone_card(page, monkeypatch, "gemini-3.6-flash")
    assert "gemini-3.6-flash" in t, t
    assert "Settings" in t, t
    assert "Retry" not in labels, labels
    assert "Switch voice model" not in labels, labels
    assert "Settings" not in labels, labels


def test_a_refusal_we_did_not_expect_is_reported_in_the_platforms_own_words(page, monkeypatch):
    """A size the app never knew, a rule it never stored: what the platform said is the sentence.

    "the post was not accepted" is the app's guess at a reason it does not know. When the platform has
    already answered with its own text, that text is the only thing he can act on (2026-12-15).
    """
    make_project(page, monkeypatch)
    monkeypatch.setattr(manager, "publish", lambda p, pid, out: {
        "status": "exported", "detail": "d", "checks": [],
        "error": "HTTP 413: Request Entity Too Large"})
    click(page, button(page, "Export pack"))
    said = snack_text(page)
    assert "Request Entity Too Large" in said, said
    assert "the post was not accepted" not in said, (
        f"the app replaced the platform's own words with its own guess: {said}")
