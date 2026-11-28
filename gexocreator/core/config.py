"""Settings and secret store. Secrets never go into project files."""
from __future__ import annotations
import json, os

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
        return {"ui_lang": "en", "text_model": "gemini-2.5-flash", "tts_model": "gemini-2.5-flash-preview-tts"}


def save_settings(d: dict) -> None:
    with open(path("settings.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)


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
    p = path("secrets", name)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value)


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
