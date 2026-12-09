"""Settings and secret store. Secrets never go into project files."""
from __future__ import annotations
import json, os
from . import atomic

HOME = os.environ.get("GEXO_HOME") or os.path.join(os.path.expanduser("~"), ".gexocreator")


def path(*parts: str) -> str:
    p = os.path.join(HOME, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def load_settings() -> dict:
    try:
        with open(path("settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"ui_lang": "en", "text_model": "", "tts_model": ""}


def save_settings(d: dict) -> None:
    atomic.write_json(path("settings.json"), d, indent=2)


def _keyring():
    try:
        import keyring  # optional
        return keyring
    except Exception:
        return None


def set_secret(name: str, value: str) -> None:
    kr = _keyring()
    if kr:
        try:
            kr.set_password("gexocreator", name, value)
            return
        except Exception:
            pass
    atomic.write_text(path("secrets", name), value, mode=0o600)


def get_secret(name: str) -> str:
    env = os.environ.get("GEXO_" + name.upper())
    if env:
        return env
    kr = _keyring()
    if kr:
        try:
            v = kr.get_password("gexocreator", name)
            if v:
                return v
        except Exception:
            pass
    try:
        with open(path("secrets", name)) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""
