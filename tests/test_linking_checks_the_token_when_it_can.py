"""Linking asks the platform when it can, and says so when it cannot.

The loss this closes: a token with a typo used to read as "Linked" the moment it was pasted, and the man found
out at the first scheduled post - in the morning, after the audience did not get anything. ad6b3bb made a
refusal take the link back, but the app still never asked at the moment of linking, so the typo survived
until a post paid for it.

Three rules, and the third is the one a quick fix gets wrong:
- a refusal (401/403) is a refusal;
- a timeout or a network that was not there is NOT a refusal: it says "not verified yet" and moves on;
- a platform with no way to check claims nothing about the token: it stays "not verified yet".
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def modules():
    import sys
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from gexocreator.publish import manager, platforms, direct, http
    return manager, platforms, direct, http


def _linked_with(tmp_path, monkeypatch, verifier):
    manager, platforms, direct, http = modules()
    monkeypatch.setattr(manager.config, "HOME", str(tmp_path / "home"))
    pid = "telegram"
    if verifier is not None:
        monkeypatch.setitem(direct.VERIFIERS, pid, verifier)
    else:
        monkeypatch.delitem(direct.VERIFIERS, pid, raising=False)
    manager.link(pid, {f: "some-token" for f in platforms.PLATFORMS[pid].fields})
    return manager, pid


def test_a_token_the_platform_refuses_at_link_time_is_not_linked(tmp_path, monkeypatch):
    manager, platforms, direct, http = modules()

    def refused(creds):
        raise http.HttpError("HTTP 401: Unauthorized")

    manager_, pid = _linked_with(tmp_path, monkeypatch, refused)
    assert manager_.is_linked(pid) is False, (
        "the platform refused the token while he was linking it, and the row would still say Linked")
    assert manager_.link_state(pid) == "refused"


def test_a_network_that_was_not_there_is_not_a_refusal(tmp_path, monkeypatch):
    manager, platforms, direct, http = modules()

    def no_network(creds):
        raise http.HttpError("network: timed out")

    manager_, pid = _linked_with(tmp_path, monkeypatch, no_network)
    assert manager_.link_state(pid) == "unverified", (
        "a timeout says nothing about the token; it must not refuse it")
    assert manager_.was_rejected(pid) is False


def test_a_platform_with_no_way_to_check_claims_nothing(tmp_path, monkeypatch):
    manager_, pid = _linked_with(tmp_path, monkeypatch, None)
    assert manager_.link_state(pid) == "unverified", (
        "nothing asked the platform, so the app cannot call this linked - and it must not call it refused")
    assert manager_.is_linked(pid) is False


def test_a_token_the_platform_accepts_is_linked(tmp_path, monkeypatch):
    manager_, pid = _linked_with(tmp_path, monkeypatch, lambda creds: True)
    assert manager_.link_state(pid) == "linked"
    assert manager_.is_linked(pid) is True


def test_the_row_writes_all_three_states_in_both_languages():
    manager, platforms, direct, http = modules()
    from gexocreator.core import i18n
    assert i18n.STRINGS["en"]["token_unverified"] == "Not linked · not verified yet"
    assert i18n.STRINGS["ar"]["token_unverified"] == "غير مربوط · لم نتحقق بعد"
    assert i18n.STRINGS["en"]["token_refused"] == "Not linked · the platform refused this token"
    src = open(os.path.join(ROOT, "gexocreator", "ui", "app.py"), encoding="utf-8").read()
    assert 'link_state(pid)' in src, "the row has to ask for the state, not infer it from one flag"
    assert 'L("token_unverified")' in src and 'L("token_refused")' in src
