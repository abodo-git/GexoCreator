# Release checklist - GexoCreator 0.9.0

The Windows package is made by the build workflow. The tag and the release are made by hand, from this
checklist. No Android package and no iOS package has been built.

## Before anything is built

1. Requirements are pinned in requirements.txt to the versions the local gates ran against (flet 1.1.4,
   Pillow 12.3.0, numpy 2.2.6, arabic-reshaper 3.1.0, python-bidi 0.6.12, pytest 9.2.0).
2. The version number is in the code: `gexocreator.__version__ == "0.9.0"`.
3. The local gates are green on the tree being released: `python3 tools/units.py run` and
   `python3 tools/units.py run --browser`, each reported only when it prints "the whole suite".
4. The known limitations in docs/RELEASE_NOTES.md are in the release text, in the same plain words.

## The build path: a workflow, not a hand build

The Windows package comes from `.github/workflows/build-windows.yml`, dispatched by hand. GitHub Actions does run
on this repository: the first run of that workflow to finish was on 2026-12-19 and produced
`GexoCreator-0.9.0-windows.zip` as a workflow artifact. Earlier notes in this file said no runner had ever been
assigned; that was wrong, and this section replaces them as of 2026-12-19. What that leaves:

- The workflow makes the zip itself, hashes it twice and uploads that exact file, so the size and sha256 quoted
  with a release belong to the attached asset rather than to a rebuild of it.
- The app's behaviour is checked by both routes: the whole unit suite and the whole browser suite run on the
  development machine and in CI on every push (.github/workflows/unit.yml, jobs `unit` and `browser`). CI also
  builds the package. Neither suite opens the package.
- **A hand check on a real Windows machine is still owed.** Nothing in packaged form has been opened by a
  person, so the list below is unmeasured rather than a green tick.
- Android needs a machine with the Android SDK and a JDK, and the owner's signing key. No Android package has
  been built.

## Windows - one command each, in order

On a Windows machine with Python 3.12 and ffmpeg on PATH (docs/PACKAGING.md section 1):

    python -m pip install -r requirements.txt
    python -m pip install flet-cli
    flet build windows --project GexoCreator --product GexoCreator --build-version 0.9.0
    # then run the app file from build\windows and make one five-scene video with a real key

What to check by hand afterwards, because no test can: the window opens by double-click, the Settings screen
saves a key, a five-scene video reaches "Play the video", the video plays, and the Arabic screens are right to
left.

## Android - one command each, in order

On a machine with the Android SDK and a JDK, with the owner's signing key:

    python -m pip install -r requirements.txt
    python -m pip install flet-cli
    flet build apk --project GexoCreator --product GexoCreator --build-version 0.9.0
    # sign, install on a phone, and make one video against a render host (see below)

The phone cannot run ffmpeg, so an Android build needs the render host path. That is not optional.

## ffmpeg: two paths, one recommendation

**Path A - bundle ffmpeg into the package.** The app then renders on the machine it runs on, with no other
software to install. It makes the package much bigger, needs a licence review (ffmpeg builds differ: LGPL and
GPL variants), and every platform's package has to carry the right binary for its architecture. Nothing here has
been tried.

**Path B - the render host.** A PC or a server runs `python -m gexocreator.server.host` with ffmpeg installed and
its own key; the phone or the laptop sends the job and gets the video back. The app already supports this
(docs/PACKAGING.md section 6), it is how the phone path is expected to work, and it keeps the package small.

**Recommendation: Path B for 0.9.0.** It is the path the code already supports and the only one that works on a
phone at all, it needs no licence work, and it can be tested today on a laptop. Path A is a later improvement for
a desktop-only release, and it needs the owner's decision on size and licensing.

## What a release needs from the owner

- A machine that can build: Windows for the .exe, Linux with the Android SDK for the .apk, macOS with Xcode for
  an iPhone build (or a decision that iOS is not a target).
- His signing key for Android, and his Apple account if iOS is in scope.
- A decision on Path A or Path B for ffmpeg.
- His explicit approval to publish. Given for the Windows 0.9.0 release on 2026-12-19.
