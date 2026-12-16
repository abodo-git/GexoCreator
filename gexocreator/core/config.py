"""Settings and secret store. Secrets never go into project files."""
from __future__ import annotations
import json, os
from . import atomic

HOME = os.environ.get("GEXO_HOME") or os.path.join(os.path.expanduser("~"), ".gexocreator")


def path(*parts: str) -> str:
    p = os.path.join(HOME, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


DEFAULTS = {"ui_lang": "en", "text_model": "", "tts_model": ""}


def load_settings() -> dict:
    """Settings are regenerable; the projects behind them are not. A settings file that cannot be read
    (truncated by an interrupted write, hand-edited, half-synced) used to raise out of the app's first line
    and keep the window shut, with no message and the project list unreachable. It is set aside as
    settings.json.bad - kept, not thrown away - and the app opens with defaults."""
    p = path("settings.json")
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else dict(DEFAULTS)
    except FileNotFoundError:
        return dict(DEFAULTS)
    except (OSError, ValueError):
        try:
            os.replace(p, p + ".bad")
            # The screen says it once, at the next start: a silent reset is a second unexplained failure on
            # top of the first. The marker is consumed by that start, so no later launch repeats it.
            with open(os.path.join(HOME, RESET_MARKER), "w", encoding="utf-8") as f:
                f.write("settings.json.bad")
        except OSError:
            pass
        return dict(DEFAULTS)


RESET_MARKER = "settings.reset-notice"


def take_reset_notice() -> str:
    """The name the unreadable settings file was kept under, once, then nothing."""
    p = os.path.join(HOME, RESET_MARKER)
    try:
        with open(p, encoding="utf-8") as f:
            name = f.read().strip() or "settings.json.bad"
    except OSError:
        return ""
    try:
        os.remove(p)
    except OSError:
        pass
    return name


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
