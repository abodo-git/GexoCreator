"""One malformed settings file must not lock the person out of every project.

`app.main` opens with `config.load_settings()`, and load_settings only caught FileNotFoundError. A
settings.json that is truncated (an interrupted write from an older build), hand-edited, or half-synced
raises JSONDecodeError there, before a single control is built: the window never opens, there is no
message, and the project list on disk is unreachable until the person finds a hidden file in
~/.gexocreator and deletes it.

The settings are regenerable; the projects are not. A file that cannot be read is set aside, not obeyed
and not silently thrown away, and the app opens with defaults.
"""
import json
import os
import sys

import pytest

from gexocreator.core import config
from gexocreator.ui import app

sys.path.insert(0, os.path.dirname(__file__))
from test_ui import FakePage  # noqa: E402  (the same fake page the other UI tests drive)


def test_a_corrupt_settings_file_does_not_keep_the_app_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("GEXO_NO_TICKER", "1")
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    monkeypatch.setattr(config, "_keyring", lambda: None)
    monkeypatch.setattr(app, "OUT", str(tmp_path / "projects"))
    bad = tmp_path / "settings.json"
    bad.write_text('{"ui_lang": "ar", "text_mod', encoding="utf-8")   # truncated mid-write

    page = FakePage()
    page.width = 1100
    app.main(page)          # today: json.JSONDecodeError, before the first control exists

    assert page.controls, "the app built nothing"
    kept = [n for n in os.listdir(tmp_path) if n.startswith("settings.json")]
    assert kept, "the unreadable settings file was thrown away instead of set aside"


def test_a_readable_settings_file_is_still_obeyed(tmp_path, monkeypatch):
    """The guard must not turn a good file into defaults."""
    monkeypatch.setattr(config, "HOME", str(tmp_path))
    (tmp_path / "settings.json").write_text(json.dumps({"ui_lang": "ar"}), encoding="utf-8")
    assert config.load_settings().get("ui_lang") == "ar"
