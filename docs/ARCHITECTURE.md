# GexoCreator architecture and phased plan

GexoCreator is a digital content production manager. One Flet app (Python) runs on
Windows, Linux, Android, iOS and web. It takes an idea to a published post:

    idea -> script (Gemini text) -> voice (Gemini TTS) -> video (code render) -> publish

## Decisions (from the owner)
- Text: Gemini only, user supplies their own API key.
- Voice: Gemini TTS models.
- Video: built by code. Animations, slides, word-timed captions, sound effects, transitions.
- UI languages: Arabic (RTL) and English.
- Publishing: direct where a platform has an official API the user can link. Everything else
  gets export (ready-to-upload file + caption pack) plus a reminder.
- Repo: abodo-git/GexoCreator. Name: GexoCreator.

## Layers
| Layer | Package | Job |
|---|---|---|
| Core | `gexocreator.core` | config, i18n, project model, secret store, Gemini client, job pipeline |
| Video | `gexocreator.video` | scene model, frame renderer (Pillow/numpy), ffmpeg encode, sfx synth, captions, transitions |
| Publish | `gexocreator.publish` | platform registry, direct publishers, export packs, reminders |
| UI | `gexocreator.ui` | Flet app: dashboard, project editor, pipeline runner, publish center, settings |

## Key design points
- Pipeline stages are pure functions on a `Project` (JSON on disk). Each stage is resumable.
- Gemini client is REST over urllib, with a `MockBackend` so every stage is testable offline.
- TTS is called per scene. The WAV length gives exact scene duration, and captions are timed
  by spreading words over that duration weighted by word length (Gemini TTS returns no timestamps).
- Renderer draws frames in Pillow, pipes raw RGB to ffmpeg. Arabic uses arabic-reshaper + python-bidi.
- Transitions: fade, slide, zoom, wipe. Scene animation: ken-burns, staggered bullets, title ease-in.
- SFX are synthesized with numpy (whoosh, pop, chime), no asset licensing issues.
- Secrets (API keys, OAuth tokens) live in the OS keyring when available, else a 0600 file. Never in project files.
- Mobile/web: ffmpeg is a desktop dependency. On Android/iOS/web the render runs on a
  user-chosen render host (same code as a small HTTP service, phase 6). Until then mobile edits projects and
  desktop/server renders.

## Publishing matrix
Direct (official API, OAuth or token): YouTube, Facebook Pages, Instagram (Graph API, business),
Threads, X, LinkedIn, TikTok (Content Posting API, needs app approval), Pinterest, Reddit,
Telegram channel (bot), Mastodon, Tumblr, WordPress, Bluesky.
Export + reminder: anything else, and any direct platform where the user has not linked credentials
or where the app review has not been approved. Export = mp4 + per-platform caption/hashtag/spec file + a local reminder.

Developer-app credentials (client IDs, app review) are the owner's to create. The app ships with the
integration code and a guided setup screen; platforms without keys degrade to export + reminder.

## Phases
1. Foundation: repo, config, i18n, project model, Gemini client + mock. (done in chunk 1)
2. Video engine: scenes -> mp4 with captions, animation, sfx, transitions. (chunk 1)
3. Pipeline + CLI: idea -> finished mp4 end to end, resumable. (chunk 1)
4. Flet UI (AR/EN, RTL), screenshot-verified.
5. Publish: registry, export packs, reminders, direct publishers (Telegram, Mastodon, Bluesky, WordPress first, then OAuth ones).
6. Scheduler/calendar, multi-account management, render host, packaging (flet build).
7. Continuous loop: tests, bug fixing, features, frame-by-frame verification of rendered output.

## Verification
- pytest: unit + an offline end-to-end render.
- Rendered video is sampled to PNG frames and inspected (captions position, RTL shaping, transitions).
- UI is screenshotted in EN and AR before it is called done.
