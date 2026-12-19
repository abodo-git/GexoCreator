# Running and packaging GexoCreator

This page is for you, not for a developer. It assumes you have the folder and nothing else.

## 1. The first run (Windows)

1. Install Python from python.org. In the installer, tick **Add python.exe to PATH**.
2. Install ffmpeg, which the app uses to write the video. In a terminal: `winget install Gyan.FFmpeg`.
   If you prefer a download, unzip it and put `ffmpeg.exe` in a folder that is on PATH.
3. Double-click **run.bat** in the app folder. It installs the Python packages the first time (a minute or two)
   and then opens the app window.

On Linux or macOS: `./run.sh` from a terminal in the same folder.

If run.bat does nothing, open a terminal in the folder and run the two lines it contains by hand, so the
error stays on screen: `python -m pip install -r requirements.txt` then `python -m gexocreator.ui`.

Those two commands, in that order, are what `.github/workflows/windows-first-run.yml` runs on windows-latest:
Python 3.12, ffmpeg installed the way step 2 installs it, the requirements line, then a demo render that has to
leave an mp4 above a size floor and pass ffprobe, and finally the app started with `--web` which has to answer on
its port. It is wired to run on every push to main, under Actions, named "windows first run".

**It runs, and it is green.** Measured 2026-12-19: the job executes on windows-latest and passed on
2026-12-19 for a1d8ba4 (run 50492775238), after a first run (09dcaae, run 50474377598) failed and found a real
defect - the app could not save a project on Windows at all, because `atomic._sync` flushed a read-only handle
and Windows refuses that; it is fixed in 94a5f09. Jobs have been executing on this repository since at least
2026-12-18. Earlier notes here said no runner had ever been assigned, which was true when it was written on
2026-12-16 and is not true now.

The Windows package is also built by CI rather than by hand: `.github/workflows/build-windows.yml` is dispatched
from the Actions tab (or by the API) and produces `GexoCreator-<version>-windows.zip`, printing its size and
sha256 in the run's log. That is the file a release carries.

What the job cannot cover even when it runs: the double-click itself (the .bat wrapper) and the window opening on a
desktop - the job drives the same commands and the same app, not a mouse.

## 2. In the browser instead of a window

    python -m gexocreator.ui --web            # then open http://127.0.0.1:8550
    python -m gexocreator.ui --web --port 8600
    python -m gexocreator.ui --web --host 0.0.0.0   # reachable from your phone on the same wifi

The address is the same every time: port 8550 unless you pass another. Verified here: the server answers
on that port. Use the computer's IP instead of 127.0.0.1 from the phone, and allow Python through the firewall
the first time Windows asks.

## 3. Your key

Settings screen → **Gemini API key** → Save, then **Test key** (it says how many models the key can use).
The key is kept on your machine (the OS keyring when there is one, otherwise a file only you can read). It is
never written into a project and never sent anywhere except to Google.

Without a key the app still runs: Demo mode is on, and anything it makes is marked **Stand-in render** on the
project screen and in the export pack, because the script and the voice are placeholders. Turn Demo mode off
in the New project screen for a real video.

## 4. Where your files are

- Projects, settings and the key: `~/.gexocreator` (`C:\Users\<you>\.gexocreator` on Windows).
- Each project is one JSON file plus its mp4 in `~/.gexocreator/projects`.
- Export packs and reminders land wherever the publish screen says; the pack holds `video.mp4`, `caption.txt`,
  `spec.json` and, for platforms without an API, a calendar reminder.
- Backup is copying that folder. Moving to another computer is the same.

## 5. Building an app file (Windows .exe, Android .apk, iPhone)

Flet turns this project into a normal app file. Two things to know first:

- The build tool is not a Python package the app needs, so it is not installed with the app:
  `pip install flet-cli`. Then `flet build windows`, `flet build apk`, `flet build ipa`, `flet build web`.
- Each target has to be built on a machine that can produce it: Windows builds on Windows, Android needs the
  Android SDK and a JDK, iPhone builds only on macOS with Xcode and an Apple developer account.

ffmpeg is the catch for packaged apps: it is a separate program, not part of Python. A packaged app with no
ffmpeg will open, edit and publish, and stop at the render with "ffmpeg is not installed or not on PATH".
So either install ffmpeg on the machine, or point the app at a render host (section 6) and let the phone or the
web page hand the render to it.

Status, so you know what you are getting: no app file has been built from this project yet. The commands above
are the ones Flet documents, and the app itself is the same code that runs from source (which the Windows job in
`.github/workflows/windows-first-run.yml` runs on every push to main), but no build has been made or tested here. When you are ready to do it, say so and it gets done on your machine with your accounts,
because the Android and Apple steps need your signing.

## 6. Render host (for phones, or a laptop that should not do the work)

Phones and browsers should not run ffmpeg. Run the host on a PC or a server:

    GEXO_HOST=0.0.0.0 GEXO_PORT=8765 GEXO_HOST_TOKEN=<a long random token> python -m gexocreator.server.host

The host needs ffmpeg, the app's Python packages, and a Gemini key (its own environment variable
`GEXO_GEMINI_KEY`, or the secret store on that machine). In the app: Settings → **Render host URL**
(for example `http://192.168.1.20:8765`) and the same token. Behind the internet, put it behind HTTPS
(a reverse proxy such as Caddy); the token travels as a bearer header.

API: `POST /jobs`, `GET /jobs/<id>`, `GET /jobs/<id>/video`, `GET /jobs/<id>/project`.
From the command line: `python -m gexocreator "idea" --host URL --token TOKEN`.

## 7. When something is wrong

| What you see | What it means |
|---|---|
| "No Gemini API key yet" | Settings → paste the key. Or leave Demo mode on for a stand-in render. |
| "The Gemini API key was rejected" | The key was deleted or wrong. Make a new one in Google AI Studio, save it in Settings. |
| "It asks for a N second wait" | Gemini is rate limiting the key. The number is what it asked for. |
| "daily quota looks used up" | The key's free allowance for the day is gone. Check the plan/billing for that key; waiting a minute will not help. |
| "ffmpeg is not installed or not on PATH" | Install ffmpeg (section 1) or use a render host (section 6). |
| The window opens but nothing happens | Look at the terminal you started it from; the message is there. |

Every failure message in the app keeps the scenes it already voiced, so **Retry** continues instead of
starting the video again from the first scene.
