"""A row that promises a post on an account the platform refused has to say the promise changed.

The queue row's promise is computed from "are the credentials stored" - can_attempt() - and a token the platform
REFUSED is still stored, so the row keeps saying "post". The app's own answer to "is this account linked" is
is_linked(), which reads link_state() and says no for a refused token. So the row promises a post on an account the
rest of the app calls Not linked, the promise_changed note never fires (it asks can_attempt too), and at fire time
the post falls back to a pack.

He reads "post" and never learns that the thing he scheduled is now a pack he has to post himself. Seeded from the
broken state: credentials stored, a refusal recorded against exactly those credentials, and a row that promised a
post with the time still ahead.
"""
import datetime
import json
import os

from gexocreator.publish import manager

from .harness import seed_project

# the sentence has to name the REFUSAL: "not linked" sends him looking for a missing account, when what
# happened is that the platform rejected this one and relinking is the thing that fixes it
REFUSED = ("You scheduled this as a post. The platform refused this account's login, so it will remind you to "
           "post by hand instead - relink it on Publish to keep it a post.")
NOT_LINKED = ("You scheduled this as a post. The account is not linked now, so it will remind you to post by "
              "hand instead - link it on Publish to keep it a post.")


def _seed_refused(home, title):
    p = seed_project(home, title=title, with_video=True)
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
    when = (datetime.datetime.now() + datetime.timedelta(hours=3)).isoformat(timespec="seconds")
    with open(os.path.join(home, "schedule.json"), "w", encoding="utf-8") as f:
        json.dump([{"id": "rf000001", "project": p, "platform": "telegram", "title": title, "when": when,
                    "status": "pending", "result": "", "promised": "post", "happened": ""}], f)
    return p


def test_a_post_promised_on_a_refused_account_says_the_promise_changed(app_factory):
    a = app_factory(seed=lambda home: _seed_refused(home, "Refused project"), size={"width": 1440, "height": 900})
    a.page.wait_for_timeout(2000)
    texts = a.texts()
    shot = a.shot("/downloads/refused_promise_1440.png",
                  proves="a queue row whose promised post sits on an account the platform refused")
    assert REFUSED in texts, (
        f"the row does not say the platform refused the account, which is the one thing he can act on: "
        f"{a.excerpt()}; frame {shot}")
    assert NOT_LINKED not in texts, (
        f"the row says the account is merely not linked, which sends him looking for a missing account instead "
        f"of relinking a refused one: {a.excerpt()}; frame {shot}")
