"""The row's promise is "will this post", and a refused token will not.

can_attempt() answers "are the credentials here"; link_state() answers "has the platform refused them". The queue
row and its promise_changed sentence used the first for a question that needs the second, so a refused account kept
its promise of a post and the sentence that exists to say the promise changed stayed silent.
"""
import os

from gexocreator.core import config
from gexocreator.publish import manager


def _with_token(tmp_path, refused: bool):
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    config.set_secret("telegram_bot_token", "123:abc")
    config.set_secret("telegram_chat_id", "-1001234")
    settings = config.load_settings()
    if refused:
        settings["link_rejected"] = {"telegram": manager._digest(manager.creds_for("telegram"))}
    config.save_settings(settings)


def test_a_refused_token_will_not_post(tmp_path):
    _with_token(tmp_path, refused=True)
    assert manager.can_attempt("telegram") is True, "the credentials are stored, so can_attempt is yes"
    assert manager.link_state("telegram") == "refused"
    assert manager.will_post("telegram") is False


def test_a_token_nobody_has_refused_still_counts(tmp_path):
    _with_token(tmp_path, refused=False)
    assert manager.link_state("telegram") == "unverified"
    assert manager.will_post("telegram") is True, "an unverified token is worth trying"


def test_no_credentials_will_not_post(tmp_path):
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    assert manager.will_post("telegram") is False
    assert manager.will_post("instagram") is False, "an export-only platform never posts"
