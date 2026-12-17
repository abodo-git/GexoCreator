"""The two states that only happen with a render host, on screen and in the app's own words.

`queued` and `interrupted` sat on the allowlist as "needs a render host", which nobody had checked. The host is
four HTTP endpoints, so the harness now starts one (tests/browser/stub_host.py) and both states are reachable:
a job the host has taken but not started says "Queued on the host", and a host that comes back without the job
tells the user it restarted instead of failing silently or looking like a hang.
"""
import json
import os

from gexocreator.core.i18n import STRINGS
from .stub_host import StubHost

QUEUED = "Queued on the host"
INTERRUPTED = "The render host restarted while this job was rendering."


def test_the_two_sentences_here_are_the_ones_the_app_ships():
    assert STRINGS["en"]["queued"] == QUEUED
    assert STRINGS["en"]["interrupted"] == INTERRUPTED


def _point_at_host(home: str, url: str):
    """The harness writes settings.json before the seed runs, so the seed can add the host."""
    path = os.path.join(home, "settings.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["host_url"] = url
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)


def _idea_box(a) -> dict:
    """The idea field, found by the name a screen reader reads for it."""
    box = a.page.evaluate(
        """() => { const e = Array.from(document.querySelectorAll('textarea,input'))
                     .find(e => (e.getAttribute('aria-label') || '') === 'Your idea');
                   if (!e) return null; const r = e.getBoundingClientRect();
                   return {x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2)}; }""")
    assert box, "the new-project form has no idea field: " + a.texts()[:300]
    return box


def test_a_job_the_host_has_taken_but_not_started_says_so(app_factory):
    with StubHost(queued_polls=6) as host:
        a = app_factory(seed=lambda home: _point_at_host(home, host.url), size={"width": 1440, "height": 900})
        a.click_label("New project", exact=True)
        box = _idea_box(a)
        a.type_into(box["x"], box["y"], "a morning routine")
        # The demo switch stopped coming up on by itself on 2026-12-17 (a new install was one tap from a
        # stand-in video that looked real). These two tests are about what the screen says while a host has
        # the job, not about the key, so they turn demo on the way a person with no key would.
        a.click_switch()
        a.click_label("Generate video", exact=True)
        said = a.wait_for_text(QUEUED, timeout=20)
        shot = a.shot("/downloads/host_queued.png", proves="the status line while the host has the job queued")
        assert said, (f"a job the host had taken said nothing about waiting: {a.texts()[:400]}; frame {shot}")
        assert host.submitted and host.submitted[0].get("idea") == "a morning routine", (
            f"the host was not sent the idea that was typed: {host.submitted[:1]}; frame {shot}")


def test_a_host_that_lost_the_job_says_it_restarted(app_factory):
    with StubHost(queued_polls=1, outcome="interrupted", error="job 1 is gone") as host:
        a = app_factory(seed=lambda home: _point_at_host(home, host.url), size={"width": 1440, "height": 900})
        a.click_label("New project", exact=True)
        box = _idea_box(a)
        a.type_into(box["x"], box["y"], "a morning routine")
        # The demo switch stopped coming up on by itself on 2026-12-17 (a new install was one tap from a
        # stand-in video that looked real). These two tests are about what the screen says while a host has
        # the job, not about the key, so they turn demo on the way a person with no key would.
        a.click_switch()
        a.click_label("Generate video", exact=True)
        said = a.wait_for_text(INTERRUPTED, timeout=25)
        shot = a.shot("/downloads/host_interrupted.png",
                      proves="the card after the host came back without the job")
        assert said, (f"a host that lost the job said nothing about it: {a.texts()[:400]}; frame {shot}")


def test_rendering_an_extra_aspect_says_which_one_finished(app_factory):
    """The variant button renders the same scenes at the aspect a platform wants. It says which one landed,
    because the user is about to upload it somewhere and the two files differ only in their frame."""
    from .harness import seed_project
    a = app_factory(seed=lambda home: seed_project(home, title="A project to post", with_video=True),
                    size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(1500)
    a.click_label("A project to post")
    a.click_label("Publish")
    a.page.wait_for_timeout(1500)
    buttons = [n for n in a.nodes() if n["role"] == "button" and "Render " in (n["label"] or "")
               and " for " in (n["label"] or "")]
    assert buttons, "the publish screen offers no extra aspect to render: " + a.texts()[:400]
    label = buttons[0]["label"]
    target = label.split("Render ")[1].split(" for ")[0]
    a.click_label(label, exact=True)
    said = a.wait_for_text(f"Rendered {target}", timeout=60)
    shot = a.shot("/downloads/variant_rendered.png",
                  proves=f"the line after the {target} variant finished")
    assert said, (f"the {target} render finished without saying so: {a.texts()[:400]}; frame {shot}")
