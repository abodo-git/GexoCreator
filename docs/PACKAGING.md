# Running and packaging GexoCreator

## Run from source (Windows / Linux / macOS)
    pip install -r requirements.txt
    python -m gexocreator.ui            # desktop window
    python -m gexocreator.ui --web      # browser
    python -m gexocreator "Your idea" --lang ar --demo   # CLI, offline mock
ffmpeg must be on PATH. Fonts are bundled in assets/fonts.
Key: Settings screen, or env GEXO_GEMINI_KEY. Data lives in ~/.gexocreator (override with GEXO_HOME).

## Packaging (Flet)
    flet build windows | linux | macos | apk | aab | ipa | web
Notes:
- Android/iOS: Python video rendering needs ffmpeg. Phones should send the project to a render host
  (planned: `gexocreator.server`, same pipeline over HTTP) or render on desktop.
- iOS builds need macOS + Xcode and an Apple developer account. Android needs the Android SDK.
- Web build runs the UI only; rendering stays server side.

## Models
Text and TTS model names are tried in a fallback order (gexocreator/core/gemini.py) because Gemini
retires and overloads models often. Override in settings.json: {"text_model": "...", "tts_model": "..."}.
