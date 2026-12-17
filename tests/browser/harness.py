"""The real app in a real browser.

These tests boot `python -m gexocreator.ui --web` against a throwaway data folder, open it in Chrome
through Playwright, and measure what is actually on the screen: where controls sit, what is clipped,
and what a tap does. The unit tests stop at the widget tree, and every browser-level defect this
project has had was invisible there.

A machine without Playwright or Chrome skips them instead of failing, so `pytest` still runs.

Two habits live in this file because both cost a round trip to learn.

Every frame keeps a caption beside it - `<frame>.png.txt` - saying which test took it and what it proves.
A frame is evidence, and evidence with no caption is read by whoever happens to open it: a reviewer read a
pale bar in one of these frames as a stray overlay and asked for it to be fixed, when it was the app's own
confirmation and the frame was the proof that the sentence was on the screen.

And when a frame shows something unexpected, the first question is whether the app drew it or the capture
did. Take the frame twice: once right after the action, once a few seconds later. A snackbar is gone by the
second frame; a layout defect is in both. That is one probe, and it settles what an argument cannot.

The general form of that, learned the expensive way: a helper that changes state for one purpose becomes a
contaminant for the next measurement in the same session. shot() parks the pointer in the corner so a tooltip
cannot sit over a row, and a wheel sequence sent afterwards from that corner scrolled nothing - which read as
"the page's scroll extent never came back" and went out as a wrong severity report. So a helper that
synthesises input establishes the state it needs instead of inheriting it: wheel_bottom() puts the pointer on
the region it is about to scroll, every time.
"""
from __future__ import annotations
import glob, json, os, socket, subprocess, sys, tempfile, time

from tools import reap
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHROME = os.environ.get("GEXO_TEST_CHROME") or "/usr/bin/google-chrome"
VIEWPORT = {"width": 430, "height": 900}          # a phone: the narrowest screen the app must survive
LAST_PAGE = []                                   # the newest page, so a failing test can save its screen


CLICK_WAITS: list = []       # (label, seconds waited, bound, missed)
NEAR_BOUND = 0.8             # a wait that lands inside the last fifth of the bound is a finding


def _record_click_wait(label: str, waited: float, bound: float, missed: bool = False) -> None:
    CLICK_WAITS.append((label, round(waited, 3), bound, missed))


def click_wait_report() -> dict:
    """What the clicks actually waited for, so the gate can say it instead of hiding it.

    A bounded wait without a record turns "the click failed" into "the click worked after some delay nobody
    looked at". The report names the longest wait, the median, and every wait that landed inside the last
    fifth of its bound - the ones that would fail again on a slower machine.
    """
    if not CLICK_WAITS:
        return {"count": 0}
    waits = sorted(w[1] for w in CLICK_WAITS)
    n = len(waits)
    median = waits[n // 2] if n % 2 else round((waits[n // 2 - 1] + waits[n // 2]) / 2, 3)
    near = [w for w in CLICK_WAITS if w[1] >= NEAR_BOUND * w[2]]
    missed = [w for w in CLICK_WAITS if w[3]]
    return {"count": n, "max": waits[-1], "median": median, "near_bound": len(near),
            "missed": len(missed), "longest": max(CLICK_WAITS, key=lambda w: w[1])[0],
            "finding": bool(near or missed)}


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _wait_up(port: int, timeout: float = 60) -> None:
    import urllib.request
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"the app did not answer on port {port}")


class AppPage:
    """A page plus the handful of moves every browser test needs."""

    def __init__(self, page, home: str):
        self.page = page
        self.home = home
        self._shot_gen: dict[str, int] = {}

    # ---- reading the screen
    def nodes(self, role: str | None = None):
        """Every semantics node, with the box the browser really gave it."""
        js = """(role) => Array.from(document.querySelectorAll('flt-semantics' + (role ? '[role="' + role + '"]' : '')))
                 .map(e => { const r = e.getBoundingClientRect();
                             return {role: e.getAttribute('role') || '', aria: (e.getAttribute('aria-label') || '').trim(),
                                     leaf: !Array.from(e.querySelectorAll('flt-semantics'))
                                             .some(c => ((c.getAttribute('aria-label') || c.textContent || '').trim())),
                                     label: (e.getAttribute('aria-label') || e.textContent || '').trim(),
                                     x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
                                     parent: (() => { const p = e.parentElement && e.parentElement.closest('flt-semantics');
                                                      if (!p) return null; const q = p.getBoundingClientRect();
                                                      return {x: Math.round(q.x), y: Math.round(q.y), w: Math.round(q.width), h: Math.round(q.height)}; })() } })"""
        return self.page.evaluate(js, role)

    def texts(self) -> str:
        return " | ".join(n["label"] for n in self.nodes() if n["label"])

    def excerpt(self, limit: int = 700) -> str:
        """This screen's text for an assertion message, cut in the MIDDLE when it is long.

        A tail cut hides the end of the screen, and a sentence that is only past the cut reads as a sentence
        that is missing - on 2026-12-17 an assertion message cut at 700 characters made a queue note look like
        it had stopped rendering, and the code was fine. Cut in the middle and say how much was dropped.
        """
        return excerpt(self.texts(), limit)

    def has_text(self, needle: str) -> bool:
        return needle in self.texts()

    def wait_until(self, ok, timeout: float = 8.0) -> bool:
        """Poll the screen: the app redraws on its own thread, so a tap lands before the view does."""
        end = time.time() + timeout
        while time.time() < end:
            if ok():
                return True
            self.page.wait_for_timeout(400)
        return False

    def wait_for_text(self, needle: str, timeout: float = 8.0) -> bool:
        return self.wait_until(lambda: self.has_text(needle), timeout)

    def wait_for_text_gone(self, needle: str, timeout: float = 8.0) -> bool:
        return self.wait_until(lambda: not self.has_text(needle), timeout)

    # ---- waiting for the app, instead of sleeping at it
    SETTLE_JS = """() => Array.from(document.querySelectorAll('flt-semantics')).map(e => {
        const r = e.getBoundingClientRect();
        return [e.getAttribute('role'), e.getAttribute('aria-label') || (e.textContent || '').trim(),
                e.getAttribute('aria-checked'), e.getAttribute('aria-selected'),
                Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)].join('~');
    }).join('|')"""

    def snapshot(self) -> str:
        """Everything a person could see change: the labels, the states and where the boxes are."""
        return self.page.evaluate(self.SETTLE_JS)

    def settled(self, timeout: float = 4.0, changed_from: str = None, quiet_ms: int = 120) -> bool:
        """Wait until the screen has stopped changing, rather than sleeping a fixed time and hoping.

        The app redraws on its own thread, so after a tap the view lands a moment later. A flat sleep is wrong
        in both directions: too short and the test reads the old screen, too long and every test pays for the
        slowest case. Measured on this machine, the boot alone was 8.15 s of which 6.20 s was two unconditional
        sleeps, and click_label slept a flat 1500 ms after every tap - which also hid whether a tap took 200 ms
        or 1400 ms, so no test could ever say a screen was slow.

        With changed_from, the wait also insists the screen actually changed first: a tap that has not started
        redrawing yet looks perfectly settled, and returning then is the race the sleep used to hide.
        """
        end = time.time() + timeout
        changed = changed_from is None
        last = None
        while time.time() < end:
            now = self.page.evaluate(self.SETTLE_JS)
            if not changed and now != changed_from:
                changed = True
            if changed and last is not None and now == last:
                self.page.wait_for_timeout(quiet_ms)
                if self.page.evaluate(self.SETTLE_JS) == now:
                    return True
            last = now
            self.page.wait_for_timeout(quiet_ms)
        return False

    # ---- acting
    def click_label(self, label: str, exact: bool = False, timeout: float = 15.0):
        """Click the button carrying this label, waiting for it to appear.

        Measured 2026-12-11/12: test_ar_card.py passed every one of its tests when each ran alone and failed
        one or two of them when the file ran whole, at the SECOND click of a test - open the project, then
        immediately click the resume button that only exists once the project screen has drawn. The old
        clicker sampled the buttons once and raised, so under a session where the previous test's app server
        was still winding down the click found nothing and the test reported a red. That red was the race,
        not the app: the same commit that closed green on dbefe19 fails the same way today, and every test in
        it passes on its own.

        Waiting for a button to EXIST is not the claim the layout tests make about WHERE it sits: those
        assertions are untouched. A button that never appears still raises, with the screen it saw.
        """
        began = time.time()
        end = began + timeout
        while True:
            loc = self.page.locator('flt-semantics[role="button"], flt-semantics[role="tab"]')
            for j in range(loc.count()):
                el = loc.nth(j)
                t = (el.get_attribute("aria-label") or el.text_content() or "").strip()
                if (t == label) if exact else (label in t):
                    # a wait is recorded, not absorbed: a screen that takes seconds to show its first
                    # button is a product problem, and a click that only just made it inside the bound is
                    # a finding rather than a pass.
                    _record_click_wait(label, time.time() - began, timeout)
                    before = self.snapshot()
                    loc.nth(j).click(force=True)
                    self.settled(changed_from=before)
                    return True
            if time.time() >= end:
                _record_click_wait(label, time.time() - began, timeout, missed=True)
                raise AssertionError(f"no button labelled {label!r} after {timeout:g}s; the screen says: "
                                     f"{self.excerpt(400)}")
            self.page.wait_for_timeout(250)

    def _switch(self, label: str):
        sw = self.page.locator('flt-semantics[role="switch"]')
        assert sw.count(), f"no switch on this screen: {self.texts()[:300]}"
        named = self.page.locator(f'flt-semantics[role="switch"][aria-label*="{label}"]')
        assert named.count(), f"no switch labelled {label!r}; switches: {[sw.nth(i).get_attribute('aria-label') or sw.nth(i).inner_text() for i in range(sw.count())]}"
        return named.first

    def click_switch(self, label: str = "Demo"):
        before = self.snapshot()
        self._switch(label).click(force=True)
        self.settled(changed_from=before)

    def switch_state(self, label: str = "Demo") -> str:
        return self._switch(label).get_attribute("aria-checked") or ""

    def open_row_menu(self, row_label: str, item: str):
        """Open a list row's trailing menu and pick one item.

        The menu button carries a name of its own ("More" / "المزيد") and is the only named control inside
        the row's box, so it is found there and clicked at its centre, then the item is picked by the name
        it shows. Until the button was given a name, the row's own label began with the word and a
        label-based click landed on the row, which opened the project instead of the menu.
        """
        row = next((n for n in self.nodes() if row_label in n["label"]), None)
        assert row, f"no row for {row_label!r}; the screen says: {self.texts()[:300]}"
        inside = [n for n in self.nodes("button")
                  if n["label"] and n["w"] < row["w"] and row["x"] <= n["x"]
                  and n["x"] + n["w"] <= row["x"] + row["w"]
                  and row["y"] <= n["y"] + n["h"] / 2 <= row["y"] + row["h"]]
        assert inside, f"the row for {row_label!r} has no menu button; nodes: {self.nodes('button')[:6]}"
        b = inside[0]
        self.page.mouse.click(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2)
        self.page.wait_for_timeout(1200)
        # the item's name sits in aria-label, not in the node's rendered text, so it is matched there
        picked = self.page.evaluate("""(item) => {
            const els = Array.from(document.querySelectorAll('flt-semantics[role="menuitem"]'));
            const el = els.find(e => ((e.getAttribute('aria-label') || e.textContent || '').trim()) === item);
            if (el) el.click();
            return !!el; }""", item)
        assert picked, f"the row menu did not offer {item!r}; the screen says: {self.texts()[:300]}"
        self.page.wait_for_timeout(1200)

    def tap(self, x: int, y: int):
        before = self.snapshot()
        self.page.mouse.click(x, y)
        self.settled(changed_from=before)

    def type_into(self, x: int, y: int, text: str) -> str:
        """Text goes into Flutter's own hidden field, so it has to be focused the way a thumb would:
        click whatever element sits at that point (the field's semantics box), then type."""
        before = self.snapshot()
        self.page.evaluate("([x, y]) => { const el = document.elementFromPoint(x, y); if (el) el.click(); }", [x, y])
        self.settled(changed_from=before, timeout=3.0)
        typed = self.snapshot()
        self.page.keyboard.type(text, delay=25)
        self.settled(changed_from=typed, timeout=3.0)
        return self.page.evaluate("() => { const t = document.querySelector('textarea,input'); return t ? t.value : ''; }")

    # Selected by extent, not by computed overflow. Measured with a confirmation bar up, the publish list's
    # semantics node carried scrollHeight 1369 against clientHeight 705 and a computed overflowY of "hidden",
    # so a helper that asked for scroll/auto found no scroller and scrolled nothing - a test that then read
    # the position got the one it never left. A scrollHeight larger than the box is the fact that makes an
    # element scrollable, whatever the DOM calls its overflow.
    SCROLLERS = """(go) => { const r = []; document.querySelectorAll('flt-semantics').forEach(e => {
        if (e.scrollHeight > e.clientHeight + 4) {
            if (go) e.scrollTop = e.scrollHeight; r.push([e.scrollHeight, e.clientHeight, e.scrollTop]); } });
        return r; }"""

    def scrollers(self):
        """[scrollHeight, clientHeight, scrollTop] of every scrolling region: clientHeight is how much of
        the screen a thumb can actually scroll."""
        return self.page.evaluate(self.SCROLLERS, False)

    def scroll_to_bottom(self, steps: int = 8) -> None:
        """Set scrollTop on the semantics scroller (a wheel event does not reach the Flutter canvas).
        Flutter builds a long list lazily, so scrollHeight grows as it goes: repeat until it stops."""
        last = None
        for _ in range(steps):
            cur = self.page.evaluate(self.SCROLLERS, True)
            self.page.wait_for_timeout(900)
            if cur == last:
                return
            last = cur

    def scroll_frac(self, f: float) -> None:
        """Put every scrolling region at a fraction of its height, so a long page can be measured in
        steps: Flutter's semantics nodes outside the viewport are clipped and cannot be sampled."""
        js = """(f) => { document.querySelectorAll('flt-semantics').forEach(e => {
            if (e.scrollHeight > e.clientHeight + 4) e.scrollTop = f * e.scrollHeight; }); }"""
        self.page.evaluate(js, f)
        self.page.wait_for_timeout(700)

    def wheel_bottom(self, x: int = 720, y: int = 400, wheels: int = 8, settle: int = 2500) -> None:
        """Wheel a scrollable region to its bottom, with the pointer put on that region first.

        The pointer move is not a formality. shot() parks it at (3,3) before every frame, and a wheel event
        sent from there goes nowhere: a sequence that scrolled nothing looks exactly like a scroll position
        that never moved, which is how a clamp was once reported as a page whose extent had been lost for
        good. Every input-synthesising helper here sets the state it needs rather than trusting what ran
        before it.
        """
        self.page.mouse.move(x, y)
        for _ in range(wheels):
            self.page.mouse.wheel(0, 800)
            self.page.wait_for_timeout(180)
        self.page.wait_for_timeout(settle)

    def park_pointer(self) -> None:
        """Move the pointer somewhere neutral before a frame is taken.

        A tooltip is drawn while the pointer rests on a control, so a frame taken straight after a click can
        carry a pale pill over the very row it was meant to show, and a frame is only evidence of what is not
        covered. The top-left corner is the app title, which opens nothing. A browser that has no mouse yet
        is not a reason to fail a measurement, so the move is best-effort.
        """
        try:
            self.page.mouse.move(3, 3)
            self.page.wait_for_timeout(250)
        except Exception:
            pass

    def shot(self, path: str, proves: str = ""):
        """A picture of the screen, with the pointer parked so no tooltip is in it, and a caption beside it.

        `proves` is what this frame is evidence of - the assertion it belongs to, in a sentence. The caption
        goes next to the frame as `<frame>.png.txt` with the test that took it, so a frame can be read later
        without the test beside it.

        The tests name their frames under /downloads, which exists on the box they were written on and
        nowhere else: on the runner that path raised PermissionError inside a test that was otherwise
        green, and every file that keeps a frame went red for it. GEXO_TEST_SHOTS moves the whole set,
        and a directory that cannot be made falls back to a temp one so a missing folder can never be
        the reason a measurement fails."""
        root = os.environ.get("GEXO_TEST_SHOTS") or os.path.dirname(path)
        try:
            os.makedirs(root, exist_ok=True)
        except OSError:
            root = tempfile.mkdtemp(prefix="gexo-shots-")
        # The process goes in the name, and the newest two generations of each frame survive. A fixed name
        # meant the next run of the same test overwrote the frame of the run that failed: measured
        # 2026-12-13, the frame that would have explained an intermittent was gone one run later, because
        # re-running the test to check it overwrote it. Each shard is its own pytest process, so the pid
        # separates shards as well as runs, and a red leaves two frames - where it ended, and where it was
        # a moment before - rather than one.
        stem, ext = os.path.splitext(os.path.basename(path))
        key = os.path.join(root, stem)
        generation = self._shot_gen.get(key, 0) + 1
        self._shot_gen[key] = generation
        out = os.path.join(root, f"{stem}__pid{os.getpid()}_g{generation}{ext}")
        self.park_pointer()
        self.page.screenshot(path=out)
        older = sorted((q for q in glob.glob(glob.escape(key) + "__pid*" + ext)), key=os.path.getmtime)
        for stale in older[:-2]:
            for name in (stale, stale + ".txt"):
                try:
                    os.remove(name)
                except OSError:
                    pass
        test = os.environ.get("PYTEST_CURRENT_TEST", "").replace(" (call)", "") or "not under pytest"
        with open(out + ".txt", "w", encoding="utf-8") as cap:
            cap.write(f"frame: {os.path.basename(out)}\n")
            cap.write(f"test: {test}\n")
            cap.write(f"proves: {proves or 'what its test asserts'}\n")
        return out


# A project title that ends in punctuation, on purpose.
#
# Two review rounds went on the trailing comma in the Arabic queue row, because a fixture title ending in a
# comma reads in a frame like a separator the row added. It is not: the row prints the title verbatim inside
# one isolate, so the comma is part of the name and stays where the user typed it - pulling it out would
# move it to the other side of the line in right-to-left flow. Keeping a title with punctuation in the seed
# holds that rule; the name below is what says the comma is deliberate, so nobody has to measure it again.
TITLE_WITH_TRAILING_COMMA = "Words project,"


def excerpt(text: str, limit: int = 700) -> str:
    """Cut a screen's text for an assertion message, in the middle, saying how much was dropped."""
    if len(text) <= limit:
        return text
    half = max(40, (limit - 40) // 2)
    return f"{text[:half]} ...(truncated, {len(text) - 2 * half} more characters)... {text[-half:]}"


def seed_project(home: str, **over) -> str:
    """A project on disk, the way the pipeline leaves one, so a test can start from a real screen."""
    from gexocreator.core.project import Project, Scene
    with_video = over.pop("with_video", False)
    p = Project(idea=over.pop("idea", "a seeded idea"), title=over.pop("title", "Seeded project"),
                caption_text="seeded caption", hashtags=["#seed"], **over)
    p.scenes = [Scene(title="First scene", narration="First scene talks about the morning.",
                      bullets=["Alpha bullet", "Beta bullet"], duration=6.0)]
    path = os.path.join(home, "projects", f"{p.id}.json")
    if with_video:
        import subprocess
        v = os.path.join(home, "projects", f"{p.id}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=1",
                        "-pix_fmt", "yuv420p", v], check=True)
        p.video_path, p.stage = v, "video"
    p.save(path)
    return path


_BOOTS = [0]


def boot_count():
    """How many app boots this process has paid for, so a boot's share of a file's cost can be measured."""
    return _BOOTS[0]


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        pytest.skip("Playwright is not installed here; browser tests skipped")
    if not os.path.exists(CHROME):
        pytest.skip(f"no Chrome at {CHROME}; set GEXO_TEST_CHROME to run the browser tests")
    return sync_playwright


@pytest.fixture(scope="module")
def _chrome():
    """One Chrome for the whole file, launched once instead of once per test.

    test_screens.py runs fifteen tests and used to launch fifteen browsers: a launch costs about a second
    and a half, so most of a hundred seconds of that file was the same browser starting again. What is
    shared here is the process, not the state - every boot still gets its own context, which is its own
    storage, against its own app server on its own port. Proven before it was trusted: all fifteen tests
    pass alone, in file order, and in reverse order with this in place.
    """
    sync_playwright = _playwright()
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield browser
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        try:
            pw.stop()
        except Exception:
            pass


@pytest.fixture
def app_factory(tmp_path, _chrome):
    """Boot the real app against a throwaway data folder and hand back its page.

    `seed` runs before the app starts, so a test can begin from a project on disk instead of
    driving the whole pipeline to get one. Every instance is torn down at the end of the test.
    """
    live = []

    def boot(seed=None, lang: str = "en", size=None, env_extra=None) -> AppPage:
        home = tmp_path / f"home{len(live)}"
        (home / "projects").mkdir(parents=True)
        (home / "settings.json").write_text(
            json.dumps({"ui_lang": lang, "text_model": "", "tts_model": ""}), encoding="utf-8")
        if seed is not None:
            seed(str(home))
        port = _free_port()
        env = dict(os.environ, GEXO_HOME=str(home), GEXO_NO_TICKER="1", PYTHONPATH=ROOT,
                   GEXO_X264_PRESET="ultrafast")
        env.pop("GEXO_GEMINI_KEY", None)
        # env_extra is applied after that pop, so a test can point the app at a stub Gemini on 127.0.0.1
        env.update(env_extra or {})
        proc = subprocess.Popen([sys.executable, "-m", "gexocreator.ui", "--web", "--port", str(port)],
                                cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        context = None
        live.append((proc, lambda: context))
        try:
            _wait_up(port)
            context = _chrome.new_context(viewport=size or VIEWPORT)
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{port}/", wait_until="load")
            # The app publishes a semantics tree only after accessibility is switched on, which is what
            # tapping the placeholder does. Waiting for that is the readiness condition; the five-second
            # sleep this replaces was paying for the slowest boot on the slowest machine every time.
            page.wait_for_selector("flt-semantics-placeholder", timeout=30000)
            page.evaluate("const e=document.querySelector('flt-semantics-placeholder'); if(e) e.click();")
            page.wait_for_function("() => document.querySelectorAll('flt-semantics').length > 5", timeout=30000)
        except Exception:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass
            proc.terminate()
            raise
        _BOOTS[0] += 1
        app = AppPage(page, str(home))
        LAST_PAGE.append(app)
        return app

    try:
        yield boot
    finally:
        for proc, get_context in live:
            c = get_context()
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass
            # What this cell's server owned while it was alive, read BEFORE it dies: once the parent is gone
            # its children are reparented and no longer answer to pgrep -P. Measured 2026-12-11, an app server
            # from a browser cell was still listening on port 42627 long after the cell ended and only a
            # manual sweep found it - a count of reaped children can pass while one survives, so the teardown
            # asks a condition and fails loudly on the first child left behind.
            before = reap.children(proc.pid)
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
            reap.assert_reaped(before, what=f"the app server on pid {proc.pid}")


@pytest.fixture
def app_page(app_factory):
    """One running app, the shape every screen test starts from."""
    return app_factory()
