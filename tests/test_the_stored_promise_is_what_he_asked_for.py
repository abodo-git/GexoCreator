"""The queue stores what he ASKED FOR, not what the app can still do - and the row is where the change is told.

scheduler.add() records promised = "post" or "remind" from manager.can_attempt() at the moment he presses Schedule.
That is a record of the request, and it is deliberately NOT kept in step with the account afterwards: the account
can be linked or refused a minute later, and rewriting the stored promise would erase the only evidence that he
asked for a post and the app could not give him one.

What tells him the promise changed is the row: promise_changed when the account is gone, promise_refused when the
platform refused it (2026-12-17). So this file pins the division, because the obvious "fix" - make the stored
promise follow the account - would delete the evidence and leave the row with nothing to compare against.

Decision recorded 2026-12-17 (parent, 12:25): the stored promise is what he asked for; the row is what tells him
the app can no longer do it.
"""
import datetime
import json
import os

from gexocreator.core import config
from gexocreator.publish import manager, scheduler


def _store_telegram(tmp_path, refused: bool):
    config.HOME = str(tmp_path / "h")
    os.makedirs(config.HOME, exist_ok=True)
    config.set_secret("telegram_bot_token", "123:abc")
    config.set_secret("telegram_chat_id", "-1001234")
    if refused:
        settings = config.load_settings()
        settings["link_rejected"] = {"telegram": manager._digest(manager.creds_for("telegram"))}
        config.save_settings(settings)


def _project_file(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"title": "P"}), encoding="utf-8")
    return str(path)


def test_a_post_he_asked_for_stays_written_down_after_the_account_is_refused(tmp_path):
    _store_telegram(tmp_path, refused=True)
    assert manager.will_post("telegram") is False, "the account is refused, so the app cannot post for him"
    it = scheduler.add(_project_file(tmp_path), "telegram", datetime.datetime.now() + datetime.timedelta(hours=2))
    assert it["promised"] == "post", (
        "the stored promise is what he asked for; rewriting it to match a refusal would erase the evidence that "
        f"the app could not keep it: {it}")


def test_a_platform_with_no_account_records_a_reminder(tmp_path):
    config.HOME = str(tmp_path / "h2")
    os.makedirs(config.HOME, exist_ok=True)
    it = scheduler.add(_project_file(tmp_path), "instagram", datetime.datetime.now() + datetime.timedelta(hours=2))
    assert it["promised"] == "remind", it


def test_the_row_is_what_tells_him_it_changed():
    """The other half of the division: the stored promise never moves, so the sentences must exist and say the
    two different things - one for an account that is gone, one for an account the platform refused."""
    from gexocreator.core.i18n import STRINGS
    for lang in ("en", "ar"):
        gone = STRINGS[lang]["promise_changed"].lower()
        refused = STRINGS[lang]["promise_refused"].lower()
        assert gone and refused and gone != refused
    assert "refus" in STRINGS["en"]["promise_refused"].lower(), STRINGS["en"]["promise_refused"]
