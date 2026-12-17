"""Three states the allowlist called unreachable, reached the way a user reaches them.

Each entry said something a test could not do. Two of those sentences were about the harness - the progress
line needs a live model, a half-finished project is never seeded - and one was about the registry, which the
publish screen already draws. All three are ordinary screens; the only thing missing was a way to get there.
"""
import json
import os

from gexocreator.core.i18n import STRINGS
from .harness import seed_project
from .stub_host import StubHost

WRITING = "Writing script"
RESUME = ("This project stopped before its video. Continue finishes it without voicing the finished "
          "scenes again.")
MANUAL = "Manual only"


def test_the_sentences_here_are_the_ones_the_app_ships():
    assert STRINGS["en"]["step_script"] == WRITING
    assert STRINGS["en"]["resume_hint"] == RESUME
    assert STRINGS["en"]["manual_only"] == MANUAL


def test_the_progress_line_says_the_script_is_being_written(app_factory):
    """The first thing a run says. A host that takes three seconds to answer its first poll is the only
    reason this needs a test at all: on a fast host the line is replaced before anyone could read it."""
    with StubHost(queued_polls=8, first_poll_delay=3.0) as host:
        a = app_factory(seed=lambda home: _point_at(home, host.url), size={"width": 1440, "height": 900})
        a.click_label("New project", exact=True)
        box = _idea_box(a)
        a.type_into(box["x"], box["y"], "a morning routine")
        # The demo switch stopped coming up on by itself on 2026-12-17 (a new install was one tap from a
        # stand-in video that looked real). This test is about the first line a run says, not about the key.
        a.click_switch()
        button = next((n for n in a.nodes() if n["label"] == "Generate video" and n["role"] == "button"), None)
        assert button, "no Generate video button: " + a.texts()[:300]
        a.page.mouse.click(button["x"] + button["w"] // 2, button["y"] + button["h"] // 2)
        seen = a.wait_for_text(WRITING, timeout=3)
        shot = a.shot("/downloads/state_writing_script.png",
                      proves="the status line while the script is being written")
        assert seen, (f"a run started without saying it was writing the script: {a.texts()[:400]}; frame {shot}")
        # And it says so without a number that cannot move: the script stage is one request, so "0% of the
        # work" was the whole truth it could ever tell while a person waited (measured 2026-12-17).
        assert "0% of the work" not in a.texts(), (
            f"the screen claims 0% of the work while the script is being written: {a.texts()[:400]}; "
            f"frame {shot}")
        assert a.wait_for_text("Queued on the host", timeout=20), (
            "the run never reached the host after the script stage: " + a.texts()[:400])


def test_a_project_that_stopped_before_its_video_says_how_to_finish_it(app_factory):
    """seed_project with no video is exactly the half-finished project the allowlist said nothing seeds."""
    a = app_factory(seed=lambda home: seed_project(home, title="A project to finish"),
                    size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(1500)
    a.click_label("A project to finish")
    a.click_label("Publish")
    a.page.wait_for_timeout(1200)
    shot = a.shot("/downloads/state_resume_hint.png",
                  proves="the hint on a project whose video never finished")
    assert a.wait_for_text(RESUME, timeout=10), (
        f"a project with no video said nothing about finishing it: {a.texts()[:500]}; frame {shot}")
    assert "Continue" in a.texts(), "the hint is there without the button that does it"


def test_a_platform_that_can_only_be_posted_by_hand_says_so(app_factory):
    """The row's second line is conditional: a direct platform says linked or not linked, an export-only one
    says manual only. Both lines have to be on the same screen for the difference to mean anything."""
    a = app_factory(seed=lambda home: seed_project(home, title="A project to post", with_video=True),
                    size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(1500)
    a.click_label("A project to post")
    a.click_label("Publish")
    a.page.wait_for_timeout(1200)
    a.scroll_to_bottom()
    texts = a.texts()
    shot = a.shot("/downloads/state_manual_only.png", proves="the export-only platform rows")
    assert MANUAL in texts, (f"no row said it can only be posted by hand: {texts[:600]}; frame {shot}")
    assert "Not linked" in texts, (
        f"every row reads manual only, so the line is not saying anything about the row: {texts[:600]}")


def _point_at(home: str, url: str):
    path = os.path.join(home, "settings.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["host_url"] = url
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)


def _idea_box(a) -> dict:
    box = a.page.evaluate(
        """() => { const e = Array.from(document.querySelectorAll('textarea,input'))
                     .find(e => (e.getAttribute('aria-label') || '') === 'Your idea');
                   if (!e) return null; const r = e.getBoundingClientRect();
                   return {x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2)}; }""")
    assert box, "the new-project form has no idea field: " + a.texts()[:300]
    return box


def test_a_due_schedule_on_an_unlinked_platform_reminds_him_to_post_it(app_factory):
    """The last line the queue can say. It is only ever said by the background ticker, which is why nothing
    had ever read it: the ticker sleeps 60 s before its first run and the suite turns it off. GEXO_TICK_SECONDS
    shortens the wait without changing the app's default, and the queue entry is seeded due."""
    import datetime
    home_box = {}

    def seed(home):
        path = seed_project(home, title="A scheduled project", with_video=True)
        home_box["path"] = path
        when = (datetime.datetime.now() - datetime.timedelta(minutes=1)).isoformat(timespec="seconds")
        with open(os.path.join(home, "schedule.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "due00001", "project": path, "platform": "instagram",
                        "title": "A scheduled project", "when": when, "status": "pending",
                        "result": "", "promised": "remind", "happened": ""}], f)

    a = app_factory(seed=seed, size={"width": 1440, "height": 900},
                    env_extra={"GEXO_NO_TICKER": "", "GEXO_TICK_SECONDS": "2"})
    said = a.wait_for_text("Exported - post it by hand", timeout=45)
    shot = a.shot("/downloads/state_reminded.png",
                  proves="the line after the queue exported a post it cannot make")
    assert said, (f"the queue exported a scheduled post without saying so: {a.texts()[:400]}; frame {shot}")
    assert home_box["path"]
