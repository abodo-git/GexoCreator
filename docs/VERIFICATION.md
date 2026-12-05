# Verification log

Real runs, not mocks. Each entry was checked by looking at the produced file or screenshot.

## 2026-12-05

**Live Arabic 9:16 end to end** (real Gemini script + real TTS, driven through the app's own handlers)
- Idea: "ثلاث نصائح لتحسين النوم العميق", content language Arabic, 9:16, 3 scenes, demo off.
- Script: Gemini returned an Arabic title, a caption and 5 Arabic hashtags; 3 scenes.
- Voice: real TTS, scene durations 12.9 s / 14.5 s / 12.2 s.
- Video: 720x1280, 43.1 s, mp4 written and playable.
- Frames checked at 5 s, 20 s and 35 s: Arabic letters joined and shaped correctly, bullets and captions right-aligned (RTL), the spoken word highlighted in the caption, audio bars tracking the voice, progress bar advancing, three different palettes.
- Evidence: `docs/frames/live_ar_916_scene1.png` .. `_scene3.png`.
- Note: Gemini took about 60 s for script + voice + render on this 1-CPU sandbox.

**Editor structural change, real re-render**
- Generated a 3-scene demo video, deleted one scene in the editor (confirmation dialog), pressed Re-render.
- Result: project on disk has 2 scenes, video re-rendered at 15.6 s, frame shows title, bullets, bars and caption intact.
- Evidence: `docs/frames/e2e_editor_frame.png`.

**Scene count reaches the renderer**
- CLI demo run with `--scenes 3`: project has 3 scenes, video is 22.9 s (the 5-scene demo is about 40 s).

**Screens, checked at desktop and phone width, English and Arabic**
- Dashboard with the project menu and the delete confirmation: `docs/frames/dashboard_menu_en.png`, `dashboard_delete_dialog.png`, `dashboard_menu_phone_ar.png`.
- Scheduled-post queue: `docs/frames/dashboard_queue_en.png`.
- Publish screen (Play / Open folder, responsive rows): `publish_desktop_en.png`, `publish_phone_ar.png`, `publish_phone_en.png`.
- Editable post caption on the publish screen: `publish_caption_en.png`, `publish_caption_ar_phone.png`.
- New project (scene count, tone presets): `new_project_en.png`, `new_project_ar_phone.png`.
- Settings (model fields, test key): `settings_phone_en.png`, `settings_desktop_ar.png`.
- Editor with per-scene delete: `editor_scenes_en.png`.

**Bidi: mixed Latin/Arabic titles inside the Arabic UI**
- A project titled "5 tips for better sleep" and one titled "5 نصائح للنوم العميق", both in the Arabic UI.
- Before the fix the Latin title rendered as "tips for better sleep 5" (leading digit pushed to the end).
- Flutter ignores `Text.rtl` in this Flet version (checked in a browser side by side with the alternatives), so Latin strings inside the RTL UI are wrapped in Unicode LRI..PDI isolates; Arabic strings are left alone.
- After the fix, checked at phone width (390x844) and desktop (1100x900): dashboard rows, publish titles and the caption box all read in their own order, Arabic text still RTL.
- Evidence: `docs/frames/bidi_phone_dashboard.png`, `bidi_phone_latin_publish.png`, `bidi_phone_arabic_publish.png`, `bidi_desktop_dashboard.png`, `bidi_desktop_latin_publish.png`, `bidi_desktop_arabic_publish.png`.

## How to repeat
- Offline: `python -m gexocreator "idea" --demo --scenes 3 --out /tmp/out`
- Tests: `python -m pytest tests -q`
- Web UI: `python -m gexocreator.ui --web`
