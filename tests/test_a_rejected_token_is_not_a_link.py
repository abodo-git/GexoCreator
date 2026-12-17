"""A token the platform rejected is not a link, and the row must stop saying it is one.

The loss: he pastes a token with a typo. The row says "Linked" and its button says "Direct publish", because
the app's idea of linked is "every credential field is a non-empty string" - nothing ever asked the platform.
He schedules a post for the morning and closes the laptop. In the morning the direct post fails, the app
falls back to an export pack, and the thing he believed was handled was not posted.

The rule: "linked" is a claim about the platform having accepted the credentials, so a rejection has to take
it back. Until then, a saved token that has not been tried is still a link - the row is allowed to be hopeful
once; it is not allowed to keep saying it after the platform has said no.
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def modules():
    """The publish layer, loaded from the repo so the real registry and the real manager are under test."""
    import sys
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from gexocreator.publish import manager, platforms, direct
    return manager, platforms, direct


def _project(tmp_path):
    from gexocreator.core import project
    p = project.Project(id="proj1", aspect="9:16", lang="en", title="t")
    d = tmp_path / "proj"
    d.mkdir(parents=True, exist_ok=True)
    vid = d / "video.mp4"
    vid.write_bytes(b"\x00" * 1024)
    p.video_path = str(vid)
    return p


def test_a_rejected_token_takes_the_link_back(tmp_path, monkeypatch):
    manager, platforms, direct = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home"))
    pid = "telegram"
    plat = platforms.PLATFORMS[pid]
    for f in plat.fields:
        manager.config.set_secret(f"{pid}_{f}", "not-a-real-token")
    assert manager.link_state(pid) == "unverified", (
        "saved and never tried: the row says so rather than claiming the platform accepted it")

    def rejected(project, creds):
        # what the transport raises for a 401 now: a typed refusal. The old version of this test raised a plain
        # RuntimeError whose message said "401", which is the string matching the typed rule replaced - a text
        # that looks like a refusal is not one.
        from gexocreator.publish import http
        raise http.AuthError("HTTP 401: Unauthorized", code=401)

    monkeypatch.setitem(direct.PUBLISHERS, pid, rejected)
    out = manager.publish(_project(tmp_path), pid, str(tmp_path / "out"))
    assert out["status"] == "exported", "a rejected direct post has to fall back to the pack"
    assert manager.is_linked(pid) is False, (
        "the platform rejected these credentials and the row would still say Linked, so he schedules the next "
        "post believing the route works")


def test_a_saved_token_that_was_never_tried_is_not_called_linked(tmp_path, monkeypatch):
    """It is also not called "Not linked": nothing has refused it, and the direct route still runs.

    2026-12-14, later the same day: this file first said a never-tried token IS a link. The parent's rule is
    stricter and righter - the row must not claim what no platform said - so the state is "unverified" and the
    publish path still uses the credentials."""
    manager, platforms, direct = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home2"))
    pid = "telegram"
    for f in platforms.PLATFORMS[pid].fields:
        manager.config.set_secret(f"{pid}_{f}", "a-token-nobody-has-tried")
    assert manager.link_state(pid) == "unverified"
    assert manager.is_linked(pid) is False


def test_a_post_that_worked_clears_a_previous_rejection(tmp_path, monkeypatch):
    """A typo he fixed by re-entering the token must not leave the platform condemned."""
    manager, platforms, direct = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home3"))
    pid = "telegram"
    for f in platforms.PLATFORMS[pid].fields:
        manager.config.set_secret(f"{pid}_{f}", "the-fixed-token")
    manager.mark_rejected(pid)
    assert manager.is_linked(pid) is False
    monkeypatch.setitem(direct.PUBLISHERS, pid, lambda project, creds: "posted-ok")
    out = manager.publish(_project(tmp_path), pid, str(tmp_path / "out3"))
    assert out["status"] == "posted"
    assert manager.is_linked(pid) is True


def test_the_row_says_the_platform_refused_it_rather_than_that_nothing_happened(tmp_path, monkeypatch):
    """He linked the account. "Not linked" would read as if his tap did nothing; the refusal is the fact."""
    manager, platforms, direct = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home4"))
    pid = "telegram"
    for f in platforms.PLATFORMS[pid].fields:
        manager.config.set_secret(f"{pid}_{f}", "a-token-with-a-typo")
    assert manager.was_rejected(pid) is False, "nothing has tried it yet"
    manager.mark_rejected(pid)
    assert manager.was_rejected(pid) is True
    assert manager.link_state(pid) == "refused"

    from gexocreator.core import i18n
    assert i18n.STRINGS["en"]["token_refused"] == "Not linked · the platform refused this token"
    assert i18n.STRINGS["ar"]["token_refused"] == "غير مربوط · رفضت المنصة هذا المفتاح"

    src = open(os.path.join(ROOT, "gexocreator", "ui", "app.py"), encoding="utf-8").read()
    assert "link_state(pid)" in src and 'L("token_refused")' in src, (
        "the row must ask for the state of these credentials, not only whether some are stored")



def test_a_message_that_says_401_is_not_a_refusal(tmp_path, monkeypatch):
    """The typed rule from the other side: text that looks like a refusal is not one.

    The regex this replaced decided a money question from a string - an exception whose message happened to
    contain "401" took the link back and fell back to a pack, while a real refusal arriving as a type it did not
    recognise would have been reported as a clean export. This holds the other direction: a bare RuntimeError
    whose message says 401 must neither take the link back nor read as a clean export.
    """
    manager, platforms, direct = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home"))
    pid = "telegram"
    for f in platforms.PLATFORMS[pid].fields:
        manager.config.set_secret(f"{pid}_{f}", "not-a-real-token")

    def text_says_401(project, creds):
        raise RuntimeError("401 Unauthorized")

    monkeypatch.setitem(direct.PUBLISHERS, pid, text_says_401)
    out = manager.publish(_project(tmp_path), pid, str(tmp_path / "out"))
    assert out["status"] == "uncertain", f"a message decided a money question: {out['status']!r}"
    assert manager.link_state(pid) != "rejected", (
        "the credentials were recorded as refused on the strength of a message, not a typed refusal")
