"""A host render that fails on this machine's disk must say so, in the words for it.

`render_remote` ends by writing the host's video with `atomic.write_bytes`, and `server/client.py` is one of the
files the hand-written write table never looked at. The claim in docs/VERIFICATION.md is that the exception
travels to the app's render action, which shows `friendly(ex)`. This holds that claim for this file: the host
call fails the way a full disk fails it, and the screen is asserted on the sentence, not on "something happened".
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from gexocreator.core.errors import friendly  # noqa: E402

DISK_EN = "Could not write to the project folder. Check free space and permissions, then press Retry."


def test_a_host_render_that_fails_on_the_disk_says_which_folder(monkeypatch, tmp_path):
    from test_ui import build, button, click, demo_on, field, go, has_text, texts
    from gexocreator.server import client as hostclient

    page = build(monkeypatch, tmp_path)
    go(page, 3)
    field(page, "Render host URL (optional)").value = "http://127.0.0.1:9000"
    field(page, "Render host token").value = "tok-9"
    click(page, button(page, "Save"))

    def refuses(*a, **k):
        # exactly what atomic.write_bytes raises when the folder will not take the host's video
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(hostclient, "render_remote", refuses)

    go(page, 1)
    field(page, "Your idea").value = "remote idea"
    # The demo switch stopped coming up on by itself on 2026-12-17 (a new install was one tap from a stand-in
    # video that looked real), and this run is a stand-in run with no key, so it says so the way a person would.
    demo_on(page)
    click(page, button(page, "Generate video"))

    assert friendly(OSError(28, "No space left on device"), "en") == DISK_EN     # the sentence itself is the one below
    assert has_text(page, DISK_EN), f"the screen says {texts(page)[-4:]!r}"
