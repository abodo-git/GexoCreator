# GexoCreator 0.9.0 - release notes

This is the first release. The version number is 0.9.0, not 1.0.0, because four things are known to be
imperfect and are listed below in plain words rather than buried.

## What it is

An app that turns one line of an idea into a finished short video: Gemini writes the script, Gemini reads it in
a voice you pick, the app draws the scenes and captions itself, and then it either publishes where an account is
linked or hands you an export pack and a reminder for the platforms that have no API. Arabic and English, both
the interface and the content.

## What has been seen working, with a real key and a real run

- A five-scene English video, from the idea line to a playable video, in about three and a half minutes.
- A five-scene Arabic video, the same path, in about two minutes, with an Arabic title written by the model
  rather than the idea line repeated.
- A run that keeps working after the browser tab is closed, and a project screen that says so when you come
  back: "A run is going on this project since 10:58. It keeps working if you close this page."
- Every call's cost recorded per project: which model answered, how many tokens, and - for the writing calls -
  how many seconds it took.
- Failures that keep the scenes already voiced, so Retry continues instead of starting the video again.
- A wrong or missing key, a busy model, an exhausted daily allowance, a missing ffmpeg: each one says what
  happened and what to do next, in the language of the screen.

## Known limitations in 0.9.0

These are recorded here so nobody meets them as a surprise. None of them stops a video being made.

1. **One card contradicts itself while a run is going.** The project screen shows "This project stopped before
   its video" and "A run is going on this project since 10:58" in the same box, with a Continue button. Both
   sentences are true of different moments; printed together they are confusing. Reading the card, trust the
   second line while the run is going.

2. **The record times the writing but not the voice.** Each project records how long the script and proofread
   calls took (around two to three seconds each). The five voice calls, which are most of a run's time, have no
   timing. So a project can say where part of a minute went, not all of it.

3. **A finished project keeps a "run is going" mark inside its file.** The screen hides it because a finished
   project says nothing, but the file still carries the mark. It is harmless today and would mislead anything
   that reads the files directly.

4. **An exhausted voice model is tried again on every scene.** When one voice model's daily allowance is gone,
   the app tries it once per scene before falling back to the other one. On the free tier that is two requests
   per scene instead of one, and half of the day's ten voice requests can be spent on failures. The fallback
   still works; it just costs more than it should.

## What has not been proven

- **No packaged build has ever been opened.** The Windows file attached to this release was made by the build
  workflow (.github/workflows/build-windows.yml) on a GitHub-hosted Windows runner; the first run of that
  workflow to finish was on 2026-12-19. Its size and sha256 are printed by the run that made it, and are the
  attached asset's own. Nobody has run the packaged app on a real Windows machine: the window opening, the key
  field saving, a five-scene video reaching play, and the Arabic screens reading right to left are all
  unmeasured in packaged form.
- **CI runs the tests, but no test opens the package.** The whole unit suite and the whole browser suite run in
  CI on every push (.github/workflows/unit.yml, jobs `unit` and `browser`), and both passed on the commit this
  release was built from. Every claim above about how the app behaves comes from those suites, run in CI and
  on the development machine, and from live runs with a real key - all of them against the app run from
  source.
- **The Windows double-click path is documented, not measured.** run.bat is the same two commands the tests run,
  but no one has double-clicked it on a clean Windows machine.

## How to run it today

See docs/PACKAGING.md, section 1: Python, ffmpeg, then run.bat on Windows or ./run.sh on Linux and macOS. The
key goes in Settings. Without a key the app still opens and makes a clearly marked stand-in video.
