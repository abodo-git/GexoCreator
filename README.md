# GexoCreator
AI content production manager (Python + Flet). Idea -> Gemini script -> Gemini TTS voice -> coded video -> publish.
See docs/ARCHITECTURE.md. Quick try (offline): `python -m gexocreator "Your idea" --demo --lang en`.
Needs ffmpeg on PATH. Set `GEXO_GEMINI_KEY` or save the key in Settings for real Gemini.

## Tests
`python -m pytest tests -q` runs everything offline: pipeline, publish, scheduler,
render host, and headless UI wiring tests (`tests/test_ui.py`) that drive the real
Flet control tree with a fake page, so no browser is needed.
