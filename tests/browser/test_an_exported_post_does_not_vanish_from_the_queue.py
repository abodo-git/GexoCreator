"""A scheduled post that became a pack must not disappear from the queue.

scheduled_section() shows rows with status pending, failed, missed and uncertain - and not "exported". So a
scheduled post that the app could not post, and exported a pack for instead, is announced once in a four-second
confirmation and then leaves nothing on the screen. The queue looks clean, and a clean queue reads as "nothing
waiting for me": he never learns there is a pack in his folder to post by hand.

Failed and missed rows stay for exactly this reason - "a row that vanishes leaves him to work out whether it went
out". An exported row is the same thing: it did not go out.
"""
import datetime
import json
import os

from gexocreator.publish import manager

from .harness import seed_project

REFUSED = ("You scheduled this as a post. The platform refused this account's login, so it will remind you to "
           "post by hand instead - relink it on Publish to keep it a post.")


def _seed_exported(home):
    p = seed_project(home, title="Exported project", with_video=True)
    secrets_dir = os.path.join(home, "secrets")
    os.makedirs(secrets_dir, exist_ok=True)
    creds = {"bot_token": "123:abc", "chat_id": "-1001234"}
    for name, value in (("telegram_bot_token", creds["bot_token"]), ("telegram_chat_id", creds["chat_id"])):
        path = os.path.join(secrets_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(value)
        os.chmod(path, 0o600)
    settings_path = os.path.join(home, "settings.json")
    with open(settings_path, encoding="utf-8") as f:
        settings = json.load(f)
    settings["link_rejected"] = {"telegram": manager._digest(creds)}
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(settings, f)
    when = (datetime.datetime.now() - datetime.timedelta(minutes=5)).isoformat(timespec="seconds")
    with open(os.path.join(home, "schedule.json"), "w", encoding="utf-8") as f:
        json.dump([{"id": "ex000001", "project": p, "platform": "telegram", "title": "Exported project",
                    "when": when, "status": "exported", "result": os.path.join(home, "exports", "pack"),
                    "promised": "post", "happened": "exported"}], f)
    return p


def test_a_post_that_became_a_pack_stays_on_the_screen(app_factory):
    a = app_factory(seed=lambda home: _seed_exported(home), size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(2000)
    texts = a.texts()
    shot = a.shot("/downloads/exported_row_1440.png",
                  proves="a queue row for a scheduled post that exported a pack instead of posting")
    assert REFUSED in texts, (
        f"the queue says nothing about the scheduled post that became a pack: {a.excerpt()}; frame {shot}")
