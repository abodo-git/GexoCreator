# Verification log

## 2026-12-15 - every constraint the app knows, and whether a post asks it

The rule this list exists for (parent, 2026-12-15): **a constraint the app knows and does not ask before
posting is the same defect as today's wrong-shape post, in another form.** So the list comes first, and it is
closed one line at a time, each with a red proof. "Asked" means the direct-post path refuses or says it
BEFORE the post leaves; "known" means the value exists in the code.

| constraint | where the app knows it | asked before a direct post? | state |
|---|---|---|---|
| aspect / shape | `Platform.aspects`, `pack_video` | YES - `publish()` refuses and the line carries the aspect check | CLOSED 2026-12-14 (1fed418) |
| token accepted by the platform | `direct.VERIFIERS`, `manager.link_state` | YES at link time, and a refusal takes the link back | CLOSED 2026-12-14 (2f047c3) |
| direct vs export-only | `Platform.mode` | YES - an export-only platform is never posted to | CLOSED (long standing) |
| video missing on disk | `spec_checks` kind "video" | NO on the direct path - `publish()` would post a path that is not there and the platform would fail | OPEN |
| duration vs `Platform.max_seconds` | `Platform.max_seconds`, `spec_checks` kind "length" | NO - a 12-minute video is posted to X (140s) or Bluesky (180s) and the refusal comes from the platform, if at all | OPEN |
| caption longer than `Platform.max_caption` | `caption_fit`, used by `_text` in direct.py | PARTLY - it IS cut before sending, but the post returns no checks, so the man is never told his words were shortened | OPEN |
| hashtags dropped to fit | `caption_fit` `dropped_tags` | PARTLY - same silence as the caption | OPEN |
| file size per platform | only inside `Platform.note` text for Bluesky ("50 MB") | NO, and not structured: the app cannot ask a number it never stored | OPEN |
| container / codec the platform accepts | nowhere | NO, and the app must not claim it - it does not know | OPEN, unknown by design |
| platform-specific account requirements (Business account, API approval) | `Platform.note` | NO, and it is a precondition the app can only state | OPEN, stated not asked |

The two "unknown by design" lines are on the list so that nobody later mistakes silence for a check: the app
does not know the container, so it must not promise anything about it.

**Every "not fixed" line in this file carries the date it was recorded and the date it was last checked.**
Three of them were still claiming open defects on 2026-12-14 after the code had fixed all three, which is the
same fault this file exists to catch: a record that outlives the thing it describes. If you write "not fixed",
write the date beside it; if you read one, check it against the code before believing it.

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

**Live English 9:16 run, real Gemini script and TTS**
- Same app path as a user takes: idea "three habits that improved my sleep", content language en, 9:16, 3 scenes, demo switch off, the user's real Gemini key.
- Result: title "3 Daily Habits That Revolutionized My Sleep", 3 scenes with titles, 3 bullets each and transitions fade/slide/zoom, audio 11.0 + 12.94 + 11.96 s, video 720x1280, h264 + aac, 39.4 s, whole job 95 s on this 1-CPU sandbox.
- Frames checked: title, accent rule, bullets, audio bars, caption with the spoken word highlighted, progress line. `docs/frames/live_en_916_scene1..3.png`.

**Bullets line up in one column (render fix)**
- Before: each bullet row was centred on its own width, so short and long bullets stair-stepped (visible in the English frames and in the Arabic ones).
- Now: every bullet shares one column edge, left in English and right in Arabic, with the dot in a fixed gutter.
- Checked by re-rendering both live projects (English 39.4 s, Arabic 43.1 s) and reading the frames: `docs/frames/live_en_916_scene1..3.png`, `docs/frames/live_ar_916_scene1.png`. `tests/test_pipeline.py::test_bullets_share_one_column_in_both_languages` reads the dot pixels out of a rendered frame and fails if they drift (verified by putting the old centring back: dots came out at 260, 63, 205).

**Queue rows keep their date and ratio order in the Arabic UI**
- Dates and ratios are numbers, so they now always read left to right, and the language/ratio tail of a project row is isolated like a title.
- Before: the queue showed "20:00 2026-12-05"; now "2026-12-05 20:00".
- Evidence: `docs/frames/queue_ar_phone.png`, `docs/frames/queue_ar_desktop.png`.

**Frame-by-frame pass over both live videos**
- Contact sheets sampled every 1.5 s across the whole English (39.4 s) and Arabic (43.1 s) videos: `docs/frames/live_en_916_contact_sheet.png`, `docs/frames/live_ar_916_contact_sheet.png`.
- Checked title fade-in, bullet stagger, audio bars following the voice (flat on pauses), caption window and highlight, slide/wipe/zoom transitions, the progress line, and the last frame. No overlaps, no clipped text, no stray glyphs. Two frames opened full size to confirm: scene 2 of the English video at 11.1 s and 24.2 s.

**Error handling: every failure path says something the user can act on**
- Publish/export, caption save, account linking and project duplication were unguarded: a permission error or a full disk would have killed the click with nothing on screen.
- Now each reports a short message in the app's language. A direct post that falls back to an export also says why: rejected login, no connection, or not accepted.
- New messages: unreadable project folder (en/ar), missing video ("Render it first").
- Tests: `test_failed_export_reports_a_reason_instead_of_raising`, `test_direct_post_failure_says_why`, `test_caption_save_failure_is_reported`, `test_friendly_messages_cover_disk_and_missing_video`.

**Mixed Arabic/Latin snackbar text**
- Checked in a browser in an RTL page: "Telegram channel: تم التصدير" reads correctly right to left, with or without isolation, because the Latin run isolates itself. Evidence: `docs/frames/bidi_snackbar_mixed.png`.

**Live English 16:9 run, real Gemini script and TTS**
- Idea "a morning routine that actually sticks", content language en, 16:9, 4 scenes, demo switch off, the user's real Gemini key (deleted after the run).
- Result: title "How to Build a Morning Routine That Actually Sticks", 4 scenes (fade, slide, zoom, wipe), narration 10.42 / 8.86 / 9.16 / 9.39 s, video 1280x720 h264 + aac, 42.2 s, whole job 53 s.
- Whole video sampled every 1.6 s (`docs/frames/live_169_contact_sheet.png`) and two frames read full size: `live_169_scene1.png`, `live_169_scene3.png`. Title, accent rule, three bullets in one column, audio bars on the voice, captions tracking speech, all three transitions, progress line. Nothing clipped at landscape width.

**Live Arabic 1:1 run, real Gemini script and TTS (found two layout defects)**
- Idea "ثلاث عادات ترفع إنتاجيتك في العمل", content language ar, 1:1, 3 scenes, demo switch off, real Gemini key (deleted after the run).
- Result: 3 scenes, narration 12.86 / 15.02 / 14.06 s, video 1024x1024 h264 + aac, 45.5 s.
- Defect 1: the audio bars were drawn on top of the last bullet. The bullet size came from the frame height, and a square frame leaves less vertical room than a portrait one, so the three bullets ran into the bar band. The bullets now shrink until the bars fit between them and the caption (portrait 37 px, landscape 36 px and square 33 px on these scenes).
- Defect 2: the accent rule under the title crossed the descenders of Arabic letters (ي ج ن). The rule is now placed under the title's ink, measured from the shaped glyphs, not under its em box.
- Verified after both fixes by re-rendering all four live projects and reading the frames and contact sheets: `docs/frames/live_11_scene1..3.png`, `docs/frames/live_11_contact_sheet.png`, and the refreshed 9:16 and 16:9 sets.
- Tests: `test_bars_never_land_on_the_bullets_in_any_aspect` walks all three aspects in both languages; it fails on the old layout.

**Export pack audit, all 13 platforms**
- Ran the real export path for every platform on a project with a 75 s, 1:1 video and a title containing a comma, semicolon and quotes.
- Every pack holds video.mp4, caption.txt, spec.json and reminder.ics. Captions are fitted per platform limit (X and Snapchat get trimmed, hashtags dropped first).
- Found: the length check never ran. The app passed 0 seconds, so a 75 s video exported for Snapchat (60 s limit) came out with no warning. The pack now reads the real length of the file with ffprobe and reports it.
- Found: the calendar reminder did not escape the title. A comma or semicolon in a title breaks the ICS line for strict clients, and long titles were not folded. Both fixed per RFC 5545 (escape \ ; , and newlines, fold at 75 octets).
- Warnings are now also spoken in the app's own language on the export snack, in both languages: `docs/frames/export_warnings_ar.png`.
- Tests: `test_export_checks_the_real_video_length`, `test_reminder_ics_escapes_and_folds_a_long_title`, `test_export_snack_mentions_a_platform_preference`, `test_export_warning_has_arabic_wording`.

**Direct publishers: a rejected login is a message, not a traceback**
- With the wrong credentials, all five direct publishers (Telegram, Mastodon, WordPress, YouTube, Bluesky) raise, and the app falls back to an export pack while keeping the reason.
- Test walks all five against a stubbed 401 and asserts the pack is still written.
- When the reason is not about the login (for example a video over Bluesky's 50 MB limit) the snack keeps the platform's own words, so the user knows what to fix.

**Render host, end to end with the current layout**
- Started the host with a token, submitted a 3-scene Arabic 1:1 job from the client, polled it, downloaded the mp4 and the project JSON: 33 s, 1024x1024, 23.7 s of video, 4.5 MB, stages queued/voice/video reported to the client, project came back as ar / 1:1 / 3 scenes.
- Wrong token: rejected with 401. Binding a public address without GEXO_HOST_TOKEN: refused.
- Frame from the host-rendered file: `docs/frames/host_1x1_ar_frame.png` (title rule clear of the Arabic descenders, caption and bars correct).

**Scenes without bullets (hook / outro)**
- Before: with no bullets the title stayed at the top anchor and the audio bars sank to the caption, leaving 361px of dead space in a 1024 square (35% of the frame).
- Now: the title, accent rule and bars are measured as one block and centred in the band above the caption, with the bars a fixed 5% of the frame below the rule.
- Frames: `docs/frames/nobullet_9x16_en.png`, `nobullet_9x16_ar.png`, `nobullet_16x9_en.png`, `nobullet_16x9_ar.png`, `nobullet_1x1_en.png`, `nobullet_1x1_ar.png`, plus `nobullet_video_9x16_ar.png` pulled from a rendered mp4 (not a direct frame call) to confirm the encoded video matches.
- Test: `test_no_bullet_scene_is_one_centred_block` checks the rule-to-bars gap is 0-12% of the frame height and that the block is not glued to the top anchor, for all three aspects and both languages.

**Captions break on punctuation; landscape bar band**
- Captions were a fixed 5-word (portrait) or 7-word (landscape) window, so a caption could open mid-phrase: the 16:9 hook read "habits, pick just one simple action that".
- Now a chunk closes after sentence punctuation, or after clause punctuation once it holds 3+ words, and falls back to the word count only when a single clause runs long. A one-word chunk folds into its neighbour, and the highlighted word is never split.
- The landscape bar band on scenes without bullets went from 9% to 16% of the frame height (ceiling lifted on scenes with bullets too); portrait and square are untouched.
- Frames pulled from rendered mp4s: `docs/frames/caption_16x9_len_cut.png` (length fallback), `caption_16x9_sentence.png` ("too ambitious." on its own), `caption_16x9_clause.png` (clause break), `caption_9x16_a.png`, `caption_9x16_b.png`.
- Test: `test_captions_break_on_punctuation` checks every chunk closes on punctuation or the word limit, in both languages and all three aspects.

**Function words stay off the end of a caption**
- A word-count cut could strand a function word: the 9:16 hook read "time every day transformed my" then "circadian rhythm.", and the 1:1 Arabic hook read "...أهم ثلاث مهام يجب" then "عليك إنهاؤها".
- Now, when the word limit is what splits a clause, a trailing article, preposition, possessive, modal or conjunction moves to the next chunk, as long as at least two words stay behind. Punctuation cuts are left alone.
- Frames from rendered mp4s: `docs/frames/caption_fnword_9x16.png` ("time every day transformed"), `caption_fnword_1x1_a.png` / `caption_fnword_1x1_b.png` (Arabic: "...ثلاث مهام" then "يجب عليك إنهاؤها قبل أي شيء آخر.").
- Test: `test_captions_never_end_on_a_function_word`, both languages and all three aspects.

**Host queue survives a client disconnect**
- Submitted a 3-scene 16:9 job over a raw socket and closed the connection the moment the job id came back, then polled from a second connection two seconds later.
- The job kept running: progress moved queued -> script -> voice -> video to done, and the second connection downloaded a 1280x720, 29.8 s mp4 (4.4 MB). Nothing was lost and no stage restarted.
- Script: the same shape as `/tmp/hoststress.py` (start the host with GEXO_HOST_TOKEN, POST, close, poll by id, download).

**Host: persisted queue, bounded pool, honest recovery**
- The job registry now lives in `jobs.json` in the host root, written as temp file + rename, so a kill during a write leaves the previous registry rather than a truncated one.
- Renders run on a pool sized from the machine (`cpu_count // 2`, overridable with GEXO_HOST_WORKERS) and `queued` means waiting for a worker.
- On startup a job that was mid-render is marked `interrupted` with a message the client can show, a job whose mp4 really finished is marked `done`, and finished jobs are left alone.
- Stress run: four 16:9 jobs submitted at once with one worker -> 1 running, 3 queued. SIGKILL mid-render, restart on the same root -> all four read `interrupted`. A fresh job after the restart rendered in 25 s and downloaded as a valid mp4. Registry on disk held all five jobs.
- Tests: `test_registry_survives_a_restart`, `test_recover_marks_unfinished_jobs_interrupted`, `test_recover_keeps_a_finished_video`, `test_pool_runs_no_more_than_its_workers`.

**Host: a job that never started goes back in line**
- `recover()` now returns the ids of jobs whose status is still `queued`, in submission order, and `serve()` submits them to the pool once the workers exist. The payload (`idea`, language, aspect, scene count, demo) is already in `jobs.json`, so nothing is needed from the client.
- A job that had started rendering is still marked `interrupted` with the same message; only jobs that never began are re-run.
- Stress run: four 16:9 jobs, two workers, SIGKILL and restart on the same root. All four finished after the restart and a requeued job downloaded as a valid mp4.
- Test: `test_recover_requeues_jobs_that_never_started` checks the order, that only queued jobs come back, that a started job stays interrupted, and that the payload is on disk.

**The phone can hand a render to a desktop from the app**
- Settings already held the host URL and token; the new-project screen now shows the host's own stage and percentage (queued, script, voice, video), and a job the host lost mid-render comes back as an amber banner with a resubmit button, with the idea text still in the field.
- The banner is rebuilt from the session, so it survives the view refresh that follows a job; the raw host message is no longer printed a second time under the localized line.
- The client now survives a blip: eight consecutive connection failures are retried before it gives up, and a 404 for a job the restarted host does not know is reported as interrupted rather than polled until the timeout.
- Frames from a real browser against a real host (`docs/frames/`): `host_ui_ar_running.png`, `host_ui_en_running.png` (live stage and percentage), `host_ui_ar_interrupted.png`, `host_ui_en_interrupted.png` (banner + resubmit, idea preserved).
- Late-kill stress run: four 16:9 jobs, two workers, killed when two were at video 22% and two were still queued. After the restart exactly two read `interrupted` with the message, and the two that never began were re-queued and finished on their own.
- Tests: `test_interrupted_host_job_offers_to_send_again`, `test_client_reports_an_interrupted_job`, `test_client_retries_a_blipped_link`.

**Re-rendering from the publish screen keeps one project, and keeps its scenes**
- Two modes on the host now: `{idea, scenes}` scripts the idea (the default for a new project), and a job carrying `project` renders those exact scenes with no re-scripting.
- In exact-scenes mode the host narrates every scene itself from a cache keyed on backend, voice and the exact narration text, so a re-render re-voices only the scenes whose text changed and reuses the rest.
- Proof: seeded a 3-scene project on disk, opened it from the projects list, clicked "Re-render on host" against a real host, then loaded a fresh session. The project kept its id, its title "Five tips for better sleep" and its scenes "Tip 1..3" - the host did not re-script it - while the video was replaced by the host's render (1280x720, 3 s). The projects directory still held exactly one json and one mp4, and the host's voice cache held three wavs.
- Frames: `docs/frames/publish_rerender_host.png` (the button), `docs/frames/publish_rerender_one_entry.png` (the list afterwards).
- Tests: `test_host_renders_the_scenes_it_is_given`, `test_voice_cache_revoices_only_changed_scenes`, and the publish re-render test now also asserts the exact project is sent.

**Projects list posters and a clean publish-time field**
- The projects list shows a frame grabbed at one second into the video, cached beside the project as `<id>.poster.jpg` and served as a data URI so the same row builds on desktop and in the browser. A project with no video keeps the film icon.
- The publish-time field label no longer carries the format template: the label is "Publish at" / "وقت النشر" and the format moved to the hint, which shows while the field is empty.
- Frames: `docs/frames/projects_poster_en.png`, `projects_poster_ar.png` (thumbnails in both directions), `publish_when_label_ar.png` (label with the field filled).
- Tests: `test_projects_list_shows_a_poster_frame`, `test_publish_when_field_carries_the_format_as_a_hint`.

**No silent caption cut**
- Every platform has a caption limit, and the app used to shorten the text with an ellipsis without telling anyone. `export.caption_fit()` now returns the text a platform will accept plus what it cost: characters lost, or the hashtags it had to drop.
- The publish screen shows that on the row before the user posts, in orange under the status line, in both languages: "caption is longer than 300 characters, 54 will be cut" / "نص المنشور أطول من 300 حرفًا وسيُحذف منه 56", and the singular form "1 hashtag dropped to fit 250 characters".
- The cut lands on a word boundary when one is within 24 characters of the limit, so a caption never ends mid-word; a single long word still falls back to a hard cut.
- The export pack's `caption.txt` holds the fitted text and `spec.json` now records `caption: {characters, limit, truncated}`, so the pack says the same thing the screen did.
- Frames: `docs/frames/caption_cut_bluesky_en.png`, `caption_cut_snapchat_en.png`, `caption_cut_bluesky_ar.png`, `caption_cut_snapchat_ar.png` (real browser, phone width, RTL and LTR).
- Tests: `test_caption_fit_reports_what_it_cuts`, `..._keeps_the_caption_and_drops_hashtags_when_it_can`, `..._does_not_cut_a_word_in_half`, `..._measures_arabic_the_same_way`, `test_spec_checks_name_the_caption_cut_only_where_it_happens`, `test_export_pack_spec_records_the_fitted_caption`, `test_publish_row_warns_before_a_platform_cuts_the_caption`, `test_publish_row_stays_quiet_when_the_caption_fits`, `test_the_caption_cut_warning_speaks_arabic`, `test_a_single_dropped_hashtag_reads_as_one`.

**Aspect variants: one project, more than one video**
- A platform that cannot take the project's aspect (TikTok and Snapchat want 9:16, YouTube wants 16:9 or 9:16) now gets an explicit button on its row: "Render 9:16 for TikTok" / "تصيير 9:16 لـ TikTok", next to the existing warning that explains why. Nothing renders in the background: thirteen platforms times every project would burn CPU and disk for videos nobody asked for.
- The render reuses the exact scenes and the per-scene audio, so nothing is re-voiced and the words, timing and edits stay as the user left them. `pipeline.render_variant()` writes `<id>.9x16.mp4` beside the main video; the project keeps its own aspect.
- The project stays one entry: the variant is recorded in the project file under `variants` and listed on the publish screen as "Extra renders: 9:16" / "نسخ إضافية: 9:16". The projects list does not gain a row.
- `export.pack_video()` picks the file per platform: a variant when the platform cannot take the native aspect, the native video otherwise. Direct posts upload the same file, and the aspect sent to the platform (Bluesky's aspectRatio, the pack's spec.json) is the real one.
- Evidence, real renders at 1 CPU: the 16:9 seed is 1280x720, the variant is 720x1280, both 8.375s, from one project JSON with `variants: {"9:16": ...}` and `aspect: 16:9` unchanged. Frames `docs/frames/variant_frame_16x9.png` and `variant_frame_9x16.png` come from those two files.
- Frames: `docs/frames/variant_row_en.png`, `variant_row_ar.png` (the button on the rows that need it, in both directions), `variant_done_en.png`, `variant_done_ar.png` (after the render: the extra render listed under the video, the button and its warning gone).
- Tests: `test_render_variant_writes_its_own_file_and_leaves_the_project_alone`, `test_pack_carries_the_variant_rendered_for_the_platform`, `test_the_aspect_warning_clears_once_the_variant_exists`, `test_a_direct_post_uploads_the_variant_when_the_platform_cannot_take_the_native_one`, `test_the_row_offers_a_render_only_where_the_aspect_does_not_fit`, `test_rendering_a_variant_keeps_one_project_and_clears_the_warning`, `test_the_variant_button_speaks_arabic`.

**One layout rule for every bullet count**
- The bar band used to be anchored near the caption whatever the text did, so a scene with two bullets left a hole between the last bullet and the bars: 387px, 30% of a 9:16 frame, and 131px (18%) in 16:9.
- Now the title, rule, bullets and bars are one block. The bars hang a fixed 5% of frame height under the last bullet's ink (measured from the ink, not from its trailing line spacing), and the block is centred in the band above the caption. One rule for two bullets, three bullets, no bullets, and a two-line title.
- The bar box is sized to the narration it carries (the median peak of the scene's own audio, sampled at 24 points) and a bar is capped at the box, so a box built for the loudest moment cannot leave air above the bars in every quieter frame.
- When a block still does not fit (long two-line title plus three bullets in 16:9), the order of surrender is: bar height down to 5% of the frame, then the two gaps down to 3%, then the bullet font. The words keep their size longest.
- Evidence: `docs/frames/layout_sheet_9x16.png` and `layout_sheet_16x9.png` are real rendered frames of a 2-bullet scene, a 3-bullet scene and a long two-line title, side by side, at 720x1280 and 1280x720. Also `layout_2bullets_9x16.png` and `layout_longtitle_16x9.png` full size.
- Tests: `test_bars_hang_a_fixed_gap_under_the_last_bullet_in_every_aspect`, `test_the_scene_block_is_centred_in_the_band_above_the_caption`, `test_a_two_line_title_keeps_the_block_inside_the_band`, `test_a_two_bullet_scene_has_no_hole_in_the_middle`, `test_the_bar_box_shrinks_to_the_narration_it_carries`.

**The scene editor: reorder, palette, transition, rebuild one project**
- Each scene row carries move up, move down and delete, plus a palette dropdown (five palettes) and a transition dropdown (fade, slide, zoom, wipe). A Save button commits the look without re-rendering.
- Re-render rebuilds only that project and now passes `cache_dir` to `stage_voice`, so a scene whose narration did not change is never re-voiced; only edited text is sent to TTS again.
- Bug found while verifying in a real browser: the scene title field was a fixed 720px wide, which pushed the move and delete buttons off a phone screen. The field expands now, and the buttons sit beside it at phone width.
- Evidence, driven in a real browser (phone viewport): moved scene 2 above scene 1, switched scene 1's palette to Forest, saved, then hit Re-render. The project JSON went `[Beta, Alpha]` with styles `[3, 0]`; the rebuilt mp4's first frame is "Beta scene" in the green Forest palette. The second project on disk kept the same mp4 mtime and size, so only the edited project was rebuilt.
- Frames: `docs/frames/editor_en.png`, `editor_ar.png` (the editor in both directions), `editor_reordered_en.png` (after the move and the palette change), `editor_rebuilt_frames.png` (two frames of the rebuilt video).
- Tests: `test_editor_reorders_scenes_and_saves_the_order`, `test_editor_saves_a_scene_palette_and_transition`, `test_editor_rebuild_reuses_the_voice_cache`, `test_the_editor_speaks_arabic`.

**Editor polish: the clipped label, a ten-second undo, and field direction**
- The first scene's label was cut by the top edge of the scroll area: a floating label draws above its field box, so the column's first row had nothing above it. The scrolling column now starts with an 18px spacer and 8px of top padding (a `Column` in this Flet build has no `padding`, so the spacer is the fix that actually moves the ink).
- Delete, move up/down and add-scene each snapshot the scene list before changing it and show an inline "Scene deleted - Undo" / "تم حذف المشهد - تراجع" bar for ten seconds. Undo restores the scenes at their old index with palette, transition, bullets and cached audio intact; the voice cache is keyed by the narration text, so a restored scene is not re-voiced. One snapshot stack serves delete, reorder and add.
- Field direction: each scene field is shown with its value wrapped in FSI..PDI (U+2068/U+2069) and stripped again when the form is collected, so the project file keeps plain text and the video path is untouched. An English narration inside the Arabic editor keeps its full stop at the end instead of rendering it at the front.
- Proven in a real browser at phone width (430x900), not by reading code: two scenes [Beta, Alpha], delete Alpha -> one scene plus the undo bar, press Undo -> both scenes back in the original order with the same text. The run asserts the restored list equals the original.
- Frames: `docs/frames/editor_undo_en.png` (the bar after the delete), `editor_undo_restored_en.png` (after Undo), and the refreshed `docs/frames/editor_en.png` / `editor_ar.png`, where "Scene 1" and "مشهد 1" are fully visible with the notch on the border.
- Tests: `test_the_first_scene_label_is_not_clipped_by_the_scroll_edge`, `test_deleting_a_scene_can_be_undone`, `test_reordering_can_be_undone`, `test_english_narration_keeps_its_full_stop_in_the_arabic_editor`.

**Undo names its scene, stacks, and a snackbar that no longer covers the nav**
- The bar names what it took: "Evening scene deleted - Undo" / "تم حذف مشهد Evening scene - تراجع". The scene title is isolated when it is Latin inside the Arabic UI, and the isolates are still stripped before the project file is written.
- Undo is a stack now, not a single slot: delete, move up/down and add-scene each push a snapshot of the scene list and Undo pops the newest. Ten seconds after the last edit the whole stack goes; a new edit restarts the clock.
- Found while answering a question about the earlier frames: the white "Done" bar across the bottom was this app's own snackbar, not the browser's toolbar. Every snackbar is now a floating SnackBar with an 80px bottom margin, so it sits above the navigation bar instead of covering its icons.
- Evidence, driven in a real browser at phone width (430x900): three scenes [Morning, Evening, Night] -> delete Morning -> delete Evening -> the bar reads "Evening scene deleted" -> Undo -> [Evening, Night] -> Undo -> [Morning, Evening, Night], each scene back at its own index with its palette and bullets.
- Frames: `docs/frames/undo_named_en.png` (the bar naming the scene, the snackbar above the nav), `undo_twice_en.png` (all three scenes back after two undos).
- Tests: `test_two_deletes_can_be_undone_in_reverse_order`, `test_the_undo_bar_names_the_scene_in_arabic`, `test_a_snackbar_sits_above_the_navigation_bar`, and the delete test now asserts the scene name instead of the generic label.

**Failure modes, each one forced for real**
- A missing key no longer falls back to the stand-in backend. `get_backend` raises `MissingKey` and the app says "No Gemini API key yet. Add one in Settings, or turn on Demo mode to try the app without one." Before this, an empty key silently produced a mock video with no warning. Forced in a browser: demo off, Generate, no key on the device.
- Invalid key, real call to Google with a junk key: "The Gemini API key was rejected. Check it in Settings, then press Retry - the run carries on from the last finished scene."
- Quota or rate limit, forced with a local stub that answers HTTP 429 to every model: "Gemini's quota or rate limit is used up. Wait a minute, then press Retry - the scenes already voiced are kept." Arabic: "انتهى حد استخدام Gemini أو وصلت لحد الطلبات. انتظر دقيقة ثم اضغط إعادة المحاولة، والمشاهد التي سُجل صوتها محفوظة."
- Network down, forced by pointing the client at a dead port: "Lost the connection to Gemini. Check the network, then press Retry - the scenes already voiced are kept."
- Every failure renders the same card: the plain sentence, what Retry keeps, a Retry button and a Settings button. Retry runs that same project object, so `stage_voice` comes back from `voice-cache` instead of re-voicing.
- Voice now saves the project after every scene, so a run that is closed mid-way keeps the scenes it finished. Forced for real: started a 5-scene demo render, killed the app process during the video stage. On disk: stage `voice`, five scenes with durations 6.08/6.08/6.08/5.70/5.70 and their audio. Reopened the app: the project is listed as "Stage: Voice", opens with "This project stopped before its video. Continue finishes it without voicing the finished scenes again." and Continue finished it to a real mp4 (`8298aea2.mp4`), stage `video`.
- Frames: `docs/frames/fail_nokey_en.png`, `fail_nokey_ar.png`, `fail_badkey_en.png`, `fail_quota_en.png`, `fail_quota_ar.png`, `fail_net_en.png`, `restart_listed_en.png`, `restart_finished_en.png`.
- Tests: `test_a_missing_key_is_an_error_not_a_silent_mock`, `test_a_voice_run_that_dies_keeps_the_scenes_it_already_voiced`, `test_the_messages_say_what_to_do_and_retry_resumes`, `test_a_missing_key_says_so_instead_of_starting_a_fake_run`, `test_retry_after_a_failure_resumes_the_same_project`, `test_a_project_that_stopped_before_its_video_offers_continue`, `test_a_finished_project_has_no_continue_button`.

**Corrections after review: the toggle, and the two kinds of 429**
- The no-key card tells him to turn Demo mode on, and the toggle used to snap back on under it: the switch was rebuilt from "no key means demo" on every render, so the evidence contradicted itself. The switch now keeps the state he set (`st["demo"]`), and the re-shot frame shows it off with the card beside it.
- A 429 is two different things. `QuotaError` carries the `retryDelay` the API itself sends; when there is one the card says how long ("It asks for a 34 second wait"), and when there is none it says the daily quota looks used up, points at the plan and billing, and does not tell him to wait a minute. The stub used for the frame returns a 34s `retryDelay`.
- The second line under the sentence ("Retry keeps the scenes already voiced...") is gone: the first sentence already says it.
- Frames re-shot: `docs/frames/fail_nokey_en.png`, `fail_quota_en.png`.
- Tests: `test_the_demo_switch_keeps_the_state_the_message_talks_about`, `test_a_rate_limit_names_the_wait_and_an_exhausted_quota_does_not`.

**Which backend made the video, and a stand-in render that says so**
- The project now records the backend that produced it: `backend` is `gemini` for the real API and `stand-in` for the offline mock. It is written by `stage_script` and `stage_voice` (so the editor's re-render keeps it right), and a project from before this change reads as unknown rather than pretending.
- The project screen carries a red banner: "Stand-in render: no Gemini key was used, so the script and the voice are placeholders, not real output. Turn Demo mode off and generate again for a real one." The projects list row says "Stand-in render" too.
- The export pack records it in `spec.json` (`backend`, `stand_in`) and puts a line in its `warnings`: "rendered with the stand-in backend (no Gemini key): the script and the voice are placeholders".
- A labelled 9:16 run, driven in a real browser: idea "three habits that improved my sleep", aspect 9:16, 3 scenes, demo on because this sandbox has no Gemini key. Result: 720x1280, 26.3 s mp4, project `backend: stand-in`, and the pack for TikTok says `stand_in: true` with the warning line. This run is a stand-in render, not Gemini output.
- Frames: `docs/frames/standin_publish_en.png` (the banner on the project screen), `docs/frames/standin_frame_9x16.png` (a frame of the rendered 9:16 video).
- Tests: `test_the_project_records_which_backend_made_it`, `test_the_export_pack_says_when_the_video_is_a_stand_in`, `test_a_real_render_pack_does_not_call_itself_a_stand_in`, `test_a_stand_in_render_is_labelled_on_the_project_screen`, `test_a_real_render_carries_no_stand_in_label`.

**Bluesky direct posting, checked against a server that speaks XRPC**
- The three calls Bluesky needs, in order: `com.atproto.server.createSession` with the handle and app password, `com.atproto.repo.uploadBlob` with the mp4 as `video/mp4`, then `com.atproto.repo.createRecord` with one `app.bsky.feed.post` carrying an `app.bsky.embed.video` (blob ref, alt, aspectRatio).
- New test drives `direct.bluesky()` through a real socket against a stub PDS, so the transport is not monkeypatched: it asserts the login body, that the uploaded body is the mp4's exact bytes with `Content-Type: video/mp4`, and the record body (`repo` = the session did, `collection` = `app.bsky.feed.post`, embed type, blob link, `aspectRatio` 9/16, `Authorization: Bearer`).
- Bluesky's limits are now checked before the login, so it never opens a session to upload something the service will refuse: over 50 MB or over 180 s raises "video is 400s, Bluesky allows 180s".
- Where the six direct publishers stand: telegram, mastodon, wordpress, youtube, facebook and bluesky are all implemented and unit-tested with a stand-in transport, and every one has a test for a rejected login. Bluesky is the only one exercised over a real socket, and it is the only one that has reached its real service (an accidental live call with fake credentials during the test above came back as a proper `HTTP 401 AuthenticationRequired`, which is the request shape being accepted at the door). None of the six has completed a real post: that needs the user's own credentials, and this sandbox has none.
- Tests: `test_bluesky_posts_a_video_over_real_http`, `test_bluesky_refuses_what_it_cannot_accept_before_logging_in`, `test_bluesky_flow`.

**Model settings: the app shows what the key can actually use**
- "Test key" now answers with more than a count. It lists the text models and the voice models this key has, in the order the app will try them, so a model can be typed into the two fields by reading it rather than guessing. Models the app cannot use (embeddings, aqa) are not offered.
- The list comes from the key itself (`list_models`), filtered against the fallback lists in `gexocreator/core/gemini.py`, so it cannot drift from what the app will really call.
- Verified in a real browser at phone width with the model endpoint pointed at a local stub (the app asked the stub, not Google): "Text models this key can use: gemini-3.5-flash, gemini-3.1-flash-lite", "Voice models this key can use: gemini-3.8-flash-tts", and the snackbar "Key works: 5 models available" for a five-model answer.
- Frame: `docs/frames/settings_models_en.png`.
- Tests: `test_test_key_lists_the_models_that_key_can_use`.

## 2026-12-05 - browser suite: what is really on a 430x900 phone screen

`tests/browser/` boots the real app (`python -m gexocreator.ui --web`) against a throwaway data
folder, opens it in Chrome at 430x900, and measures the rendered page instead of the widget tree.
It runs in the same command as the unit suite: `python -m pytest tests -q`. A machine without
Playwright or Chrome skips these tests instead of failing.

Six tests, all passing:

- `test_every_control_is_inside_the_viewport_with_a_hit_area` walks Projects, Publish, Editor,
  New project and Settings: every button, tab, switch and field has a non-zero hit area, stays
  inside the 430px width, starts at or below the top edge, and on the four screens that fit a
  phone it is not cut by the bottom edge. The failure message prints the control's label and the
  box it got.
- `test_the_scene_rows_icon_buttons_are_on_screen_and_tappable` checks the Move up, Move down and
  Delete scene tooltips each have a button of at least 32x32 under them. This is the regression
  the suite exists for: a fixed-width field pushed those buttons past the right edge.
- `test_no_label_overflows_the_box_it_sits_in` measures every label's box against the 430px width
  and against a floor of 4px a character per line, which catches a banner running off its card and
  a label squeezed into a sliver.
- `test_tapping_a_project_row_opens_that_project` taps the row and waits for the project page.
- `test_the_resume_card_continue_actually_continues` taps Continue, waits for the card to go, then
  reads the project file until its stage leaves `script`. The tap, not the handler, is what is
  proven.
- `test_the_no_key_card_agrees_with_the_switch_beside_it` turns Demo mode off, presses Generate and
  asserts the card says a key is missing while `aria-checked` reads `false`.

A failing test saves its screen to `tests/browser/failures/<test>.png`.

Not covered yet: scrolling a long screen and re-measuring it. A wheel event does not reach the
Flutter canvas through the semantics layer, so the vertical check only runs at the top of each
screen; a control stranded past the end of the publish list would still be missed. The
render-geometry test (decode a frame, measure the bar band against the last bullet's ink in all
three aspects) is still to come.

## 2026-12-05 - does the browser suite bite? (deliberate-break check)

Each known bug was put back, the suite run, then reverted with `git checkout`.

- Stand-in banner fixed at 560px inside a 382px card: first run PASSED (wrong test: the seeded projects had no
  banner, and the banner's box was clipped inside the viewport). Fixed: the seed uses `backend="stand-in"` and a
  label whose box is shorter than its text needs is flagged. Now fails with: `Publish (top): 'Stand-in render: no
  Gemini key was u' at 62,128 344x38 is cut off: 157 characters need 3 line(s), at least 42px, and the box is 38px
  tall`. The real code passes. The 5px/char and 14px/line floors are a heuristic, not a pixel measurement.
- Scene title field back to a fixed 720px: FAILS, with the buttons missing from the tree (message prints counts).
- Idea field fixed at 720px on New project: PASSES. Not caught. Flutter clips the semantics boxes to the viewport,
  so an overwide field looks fine to the tree. Needs a pixel check; open.
- Unclickable Continue (resume card wrapped in a ListTile with a no-op tap): FAILS with "Continue left the resume card in place, so the tap did nothing". Reverted.

## 2026-12-05 - one clamped width for every control

The idea-field break passed the browser suite because Flutter clips the semantics tree to the viewport.
The cause is fixed instead: `fit(w)` in `ui/app.py` is the only place a width over 200 is set; it clamps to
the screen minus the 24px body padding (floor 160). `tests/test_widths.py` parses `app.py` and fails on any
literal `width=` over 200 outside `ft.Image`. Break re-run (idea field `width=720`): FAILS with
"app.py:345 ft.TextField(width=720) expected a width <= 200 or fit(720), got a fixed 720px on a 430px phone".
Reverted. Unit suite 156 passed in 53s; browser suite 6 passed in 85s (run as two commands here because
the sandbox call limit is 2 minutes; `python -m pytest tests -q` runs both).
Unproven: that `fit` clamps correctly on a live resize; the browser tests run at one width (430).

## 2026-12-05 - the layout rule measured on a decoded frame

`tests/test_frame_geometry.py` renders a real frame (`SceneRenderer.frame`, bars at full height), finds the ink
by colour (near-white text, palette-accent bars) and measures, in 16:9, 9:16 and 1:1, in English and Arabic:
(1) the bars start H*0.05 (+/- 1.2% of H) under the last bullet's ink; (2) the air above the title's ink and
below the bars inside the band above the caption match within 1.2% of H.

First run found a real defect the layout-model tests could not: the block sat 9-10px low in every aspect.
The unit tests centred the title's em box; the ink starts about 20px (Latin) to 43px (Arabic) below it. Fix:
`title_off` (the title's ink offset) is part of the centring, and the fit uses the band less that offset.
That tightened 1:1 with an Arabic two-line title: the bullets fell to 19px and the gap to 34px (expected 51).
Fix: the title steps down (1.0, 0.88, 0.78, 0.7) until the bullets stay at 24px or more and the gaps hold.
Now 1:1 Arabic bullets are 27px. The old layout unit tests were measuring box edges; they now include
`title_off` and still pass.

Break check: bar band forced to a fixed 60% of the height: all 12 geometry tests FAIL, e.g. "9:16 en: the bars
start 205px under the last bullet's ink (ink ends row 564, bars start row 769); expected 64px +/- 15" and
"16:9 2 bullets: 20px of air above the title and -63px below the bars inside the band 72..467". Reverted.

Frames: `docs/frames/frame_1x1_ar.png`, `frame_9x16_en.png`, `frame_16x9_en.png` (no caption in them: the band is
the space above where it goes). Unit suite 168 passed in 56s (browser suite, 6 tests, unchanged: 85s).
Unproven: the colour-based ink finder assumes the default palette; other palettes have other accents.

## 2026-12-05 - bar profile, every palette, and the scroll attempt

- Bar shape. The "flat fence with one spike" in `frame_1x1_ar.png` came from two things. The geometry fixture draws
  every bar at 1.0 (so the box is measured at its tallest), so that frame was flat by construction. And the
  only audio on this machine is the stand-in backend's pure tone, which has one loud band over a 0.12 floor: for
  that audio the profile really is a floor and a spike (tone at 2.0s: 2 distinct heights; at 0.75s: 4). For a
  synthetic voice-shaped signal (wandering fundamental, harmonics, syllable-rate loudness, breath noise) the
  sampling gives a spread of heights. `test_the_bars_have_a_profile_for_voice_like_audio` asserts >= 6 distinct heights
  and a loudest bar >= 0.3 above the median; the tone fails it, the voice-like signal passes. Unproven on real Gemini
  speech: no real voice audio is on this machine and no live run was made. Frames now use voice-shaped bars.
- Palettes 1-4 in all three aspects pass the gap and centring checks (24 cases).
- Scroll. Wheel and PageDown do nothing through the semantics layer. Setting `scrollTop` on the one semantics node with
  `overflow-y: scroll` does scroll the Publish screen (scrollTop 1124 of 1404, 280px visible), but the reported
  boxes after scrolling put the last button at y=823, under the nav bar at 820, which I cannot tell apart from a
  positioning lag in the semantics tree. So no bottom-of-screen assertion was added: it would be a guess. Recorded, not solved.

## 2026-12-05 - full render after the layout change (demo mode, stand-in audio, no key)

3 scenes each, through `run_all` and ffmpeg (ultrafast): 16:9 EN 1280x720 21.8s, 9:16 EN 720x1280 21.8s,
1:1 AR 1024x1024 18.0s, each h264 + aac, rendered in 14-16s. One frame from each at t=4s:
`docs/frames/render_16x9_en.png`, `render_9x16_en.png`, `render_1x1_ar.png`. Looked at the 9:16 EN and 1:1 AR
frames: two-bullet scenes, title/rule/bullets/bars as one block, caption pill below, Arabic right-anchored. The
16:9 frame was not looked at by eye. Bars are the stand-in tone's floor-and-spike, as recorded above.

## 2026-12-05 - palettes and bullet counts by eye; captions of very long words

- `docs/frames/palettes_counts_9x16.png`: all 5 palettes x 1, 2 and 3 bullets at 9:16 with voice-shaped bars,
  looked at by eye. The title rule, bullets and bars read as one block in every cell; accent colours
  carry through to the dots, the rule and the bars. The geometry test now also runs with 1 bullet (28 cases pass).
- Captions. New `tests/test_caption_bounds.py` decodes frames with a chunk of very long words (English
  20-char words, long Arabic words) in all three aspects and measures the caption pill against the bars and the
  frame width. It FAILED on first run: "9:16 en t=0.1: the caption starts at row 801 but the bars end at row 838; they overlap by 37px"
  and "1:1 en t=0.1: the caption starts at row 430 but the bars end at row 646; they overlap by 216px". The pill grew
  upward one line per long word. Fix in `_captions`: the font steps down to 62% of its size before the line limit
  (3 portrait, 2 landscape) is exceeded, and if it still does not fit only the lines around the spoken word are shown.
  Now 6 of 6 pass. `docs/frames/caption_long_words.png` shows 9:16 EN, 9:16 AR and 1:1 EN, looked at by eye.
  Caveat: the words in the test are extreme (20+ letters), the limit is a guard, not a typical case.
- Unit suite: 190 passed in 59s.

## 2026-12-05 RTL mixed text (Latin, symbols, digits inside Arabic)

Defect: the Arabic face has no Latin letters, brackets or "$". They drew as empty boxes in the video, and a line opening with a Latin word was laid out left to right.
Fix: `MixedFont` borrows the Latin face for those runs on one baseline; `shape(s, rtl=True)` forces right-to-left base direction.
Seen by eye: `docs/frames/rtl_mixed_9x16.png` (Notion, Python, Habits, $5.99, parentheses, digits render; title and bullets read in RTL order).
Tests: `tests/test_rtl_mixed.py`, 4 cases. Deliberate breaks: Latin face disabled -> 2 fail; base direction removed -> 1 fails. Restored -> 4 pass.
Not verified by eye: the "iPhone 15 Pro (Google Docs)" caption chunk was not on screen. Bracket mirroring was not checked.

## 2026-12-05 RTL mixed text, second pass (number-hyphen-word, brackets)

Defects found on review: "2-minute rule" drew as "minute rule-2" (hyphen between a number and a letter takes the RTL direction); a bracket pair around a Latin phrase at line end lost its closing bracket to the far left, mirrored.
Fix: a left-to-right mark in front of Latin tokens that start with a digit, and around bracket pairs that hold only Latin text. The mark is stripped after reordering.
Seen by eye: `docs/frames/rtl_mixed2_9x16.png` (2-minute rule, iPhone 15 Pro (Docs), [Google Docs] all in correct order).
Tests: 7 in `tests/test_rtl_mixed.py`; unit suite 197 passed. Breaks: mark removed from the number token -> fails; mark removed from the bracket rule -> fails; bracket mirroring swapped -> fails.
Not covered: a bracket pair split across two wrapped lines; nested brackets.

## 2026-12-05 RTL: bracket pair split by line wrapping

Defect: when wrapping split "[2-minute rule]" over two lines, each lone bracket was treated as a right-to-left neutral, so the closing bracket jumped to the far end and the opening one floated away from its word.
Fix: a lone bracket (its partner is not on the line) next to a Latin word gets a left-to-right mark, so it stays with that word.
Seen by eye at 2x: `docs/frames/rtl_split_bracket_9x16.png` ("[2-minute" and "rule]" each hug their word; "(Notion يوميا)" and "(Docs)" unchanged).
Tests: 8 in `tests/test_rtl_mixed.py`. Break: lone-bracket rule disabled -> fails. Restored -> passes.
Not covered: nested brackets; a split pair whose halves touch Arabic rather than Latin.

## 2026-12-05 Publish screen scroll

Method: the earlier wheel-event scroll never moved the page. Setting scrollTop on the semantics scroller does, and Flutter builds the list lazily so scrollHeight grows until it settles (1313 -> 1481), which explains the earlier unexplained "last button under the tab bar" reading: it was taken mid-scroll.
Finding: no control hidden under the tab bar. After the scroll settled the last Export pack ended at y=778, tab bar at 820 (screenshot checked).
Real defect found by the same look: the header (banner, video, caption, Publish at, about 540px) was fixed and only the platform list scrolled, so a 900px phone gave the list a 193px scroll viewport.
Fix: the whole Publish screen is one scrolling column (scroll viewport now 705px). Seen at the bottom of the scroll: `docs/frames/publish_scrolled_430.png`.
Test: `test_publish_scrolls_as_one_screen_and_its_last_control_clears_the_tab_bar`. Break (old layout restored): fails with "only 193px of the 900px screen scrolls". Browser suite 7 passed.
Not covered: scroll on Editor and Settings (they fit a phone with these seeds), and the Projects list with many projects.

## 2026-12-05 Cover thumbnail

New: `video/cover.py` draws a cover still per video (first scene's palette or picture, title centred and large, accent bar, logo), at the video's aspect, AR/EN with the mixed-text and RTL fixes. `stage_video` and `render_variant` write `<video>.cover.png` beside the video; export packs now carry `cover.png`.
First draft was a re-use of the slide layout and was bad (title pinned at the top, 40% of the frame empty). Second draft centred by line boxes and the accent bar cut through the Latin word "Notion" in an Arabic title (box versus ink again). Final draft measures the ink on its own sheet and places bar and centring by it.
Seen by eye: `docs/frames/covers.png` (9:16 EN, 16:9 AR with Latin, 1:1 EN with a long title wrapped to 4 lines).
Tests: `tests/test_cover.py`, 14 cases (3 aspects x EN/AR x short/long titles measured from pixels: centred within 2% of height, gap letters-to-bar, margins; palette follows scene style; video stage writes the cover; export pack copies it). Breaks: bar placed by line box -> 6 failures with numbers (gap -20px, centre 328 vs 360); cover call removed -> fails.
Not covered: a cover over a real picture background (only gradient backgrounds checked), the cover is not shown in the app UI yet.

## 2026-12-05 Music bed: measured, then fixed; moods and volume

Measured the existing bed first (voice-shaped signal, voice RMS -12.7 dBFS): bed under narration was -36.5 dBFS, 23.8 dB under the voice, and -40 dBFS in the gaps. Ducking to 0.45 was pointless at that level. Normal mixes sit 12-18 dB under the voice.
Fixes, each found by measuring or by the spectrogram (`docs/frames/music_spectrograms.png`, viewed):
- the bed is scaled to a fixed RMS (-23 dBFS alone), now 15.3 dB under the voice, duck 0.5 (-6 dB), back to full after narration;
- the slow swell went to zero, so the bed faded to silence every 8 s (visible as a black band in the first spectrogram); it now moves by about 3 dB;
- chord changes had a fade-out and fade-in that dipped the level about 10 dB at every change; chords now crossfade.
New: moods calm and upbeat (C-G-Am-F with a soft eighth-note pulse at 112 bpm), project fields `music` (calm | upbeat | off) and `music_volume` (0.6 / 1.0 / 1.6), two dropdowns on New project (`docs/frames/new_project_music.png`, viewed). Old project files load with the defaults.
Tests: `tests/test_music.py`, 10 cases: voice-to-bed 12-18 dB, gap level, ducking gain 0.5 and return to 1.0 (least squares on the difference of two mixes), volume steps in dB, no clipping at the loud setting, off and unknown mood silent, spectral pulse at 3.73 Hz only in upbeat, calm pad tones on the Am chord, no hiss above 6 kHz, no silence dips, and a real mp4 per mood decoded with ffmpeg whose level is above the no-music one.
Breaks: bed level back to the old -31.5 -> fails (22.8 dB); duck 1.0 -> fails (8.3 dB); pulse disabled -> fails; swell back to full depth -> fails (49.6 dB variation). Crossfade removed (overlap 0.001) was NOT caught: a hard cut produced no larger sample jump than the pad's own slope. The dip test did catch the old fade-in/out shape before the fix (13 dB variation).
Not judged by ear: nothing here says it sounds good, only that levels, ducking and spectrum are right. Dropdown selection was not driven in the browser (Flutter dropdowns); the setting reaching the mp4 is covered by the render test.

## 2026-12-05 Hook-first script option (plumbing only)

New: project fields `hook_first` and `hook`; a "Hook first" switch on New project (default on); `build_script_prompt` adds the hook rules and a `hook` JSON field only when asked (the normal prompt is unchanged, line for line). Rules: scene 1 narration starts with the hook, at most 12 words, no greeting or "in this video", scene 1 title is its short form, last scene ends with a call to action.
Pipeline: `stage_script` checks the reply (`hook_problems`: missing hook, over 14 words, greeting, narration not starting with the hook), retries once naming the reason, and if the second reply is still bad repairs it from scene 1's first sentence instead of failing. The tone picker already existed, so it was not added.
Tests: `tests/test_hook.py` (16) and one UI test that the switch and the two music dropdowns reach the Project. Breaks: retry removed -> fails; greeting check removed -> 4 fail; pipeline ignoring hook_first -> 4 fail; rules dropped from the prompt -> 2 fail. Unit suite 238 passed. Two existing UI tests picked "the first Switch" and broke when a second switch appeared; they now find the Demo switch by label.
NOT proven: that Gemini follows the rules. Everything above uses the stand-in backend and scripted fake replies. The stand-in's hook is a template ("Why does habits matter more than you think?"), not a quality sample. A live run with a key is the only test of the real behaviour.
Browser: the New project screen with the new switch passes the viewport, width and label-overflow checks (7 passed); the harness switch helpers now pick a switch by label.

## 2026-12-05 Scene timing: pause after scene, cut measured on a real mp4

Already there before this chunk: per-scene transition dropdown in the editor (fade, slide, zoom, wipe). New: `Scene.pause` (0 to 10 s of silent hold after the narration), a "Pause after scene" dropdown (0, 0.5, 1, 2, 3 s) in the editor, and one `scene_len()` used for the frames, the audio and the total (three places had their own copy of the formula).
Tests: `tests/test_timing.py` renders two 9:16 videos (scene palettes differ, pause 0 and 2 s) and decodes frames with ffmpeg: the palette on screen 0.25 s before the cut and 0.25 s after the transition is the right scene; with the pause, the moment where the plain video had already cut is still scene 0; the decoded duration matches the scene lengths within 0.25 s and differs by the 2 s; the pause window is silent (RMS under 0.01). Breaks: frames ignoring the pause -> fails (scene 1 on screen where scene 0 should be); audio and total ignoring it -> 2 fail (5.67 s against 7.70 s; RMS 0.0617). Plus a UI test that the pause is saved per scene. Unit 230 passed (without test_music and test_timing, which pass separately: 10 and 4); the whole unit suite now exceeds the 110 s call limit, so it runs in two commands.
Seen: `docs/frames/editor_pause_430.png` (the extra dropdown fits the 430 px editor beside Transition).
Not covered: crossfade shape between scenes (blend is unchanged and not measured beyond which scene is on screen), pause with music on, pause on the last scene.

## 2026-12-05 Cover in the app, and cover over a real picture

App: Publish shows the project's cover above the video path (`cover_src`; a project made before covers existed gets its cover drawn on first view). Browser test `test_publish_shows_the_cover_image_inside_the_viewport`: the image has a semantics label, is at least 120x60 and inside the 430 px viewport. Break (cover row removed) -> fails. Seen: a Publish screenshot with the cover (`docs/frames/publish_cover_430.png` was taken before the seed had a video and shows no cover; the passing run's frame was viewed, cover visible above the path). The harness seed gained `with_video=True` (a 1 s ffmpeg clip).
Picture check: covers over a white photo, a hard checkerboard and bright noise, both portrait and landscape. First measurement said 2:1 contrast and I nearly reported a defect in the slides too. That number was wrong: I had used encoded sRGB values as luminance. With WCAG relative luminance, slide text over a white picture is 4.5:1 and over a sky-like photo 4.8:1, which meets AA and is not a defect.
The cover now gets a soft dark panel behind the title when it sits on a picture. The test demands 7:1 (AAA, covers are read as small thumbnails); without the panel it fails with 4.5, 6.4 and 6.0; with it, 20 cover tests pass. Seen: `docs/frames/cover_over_photo.png` (EN and AR over a bright blurred photo, readable).
Not checked: a real photograph (only synthetic pictures), and the panel's look on 1:1.

## 2026-12-05 RTL: nested brackets

Checked four nested cases (Latin pair with an inner pair, Arabic pair around an inner Latin pair, pair in pair, Arabic pair after Latin). The existing handling already gives the right result, so no code change. Expected visual strings were worked out by hand from the bidi rules before looking at the output, then asserted (`_vis`, Arabic runs collapsed to "A"). Seen at 2x: `docs/frames/rtl_nested_9x16.png` (Latin units whole; "[ب]" mirrored at the left end).
Break: bracket-pair rule removed -> 2 fail, but only the Arabic-pair case and the earlier single-pair test; the three Latin-nested cases pass without the rule because the plain bidi algorithm already handles them. So those three are regression guards, not proof the rule is needed.
Not covered: brackets split by wrapping inside a nested pair; unbalanced nesting.

## 2026-12-05 Timing gaps closed (crossfade shape, pause with music, pause on last scene)

- Crossfade: mix factor read from a background patch of decoded frames at 5 points: 0.44 0.76 0.89 0.95 0.98 against render.ease 0.42 0.70 0.88 0.96 1.00 (tolerance 0.2). The curve is ease-out, not smooth-step; my first bound assumed the wrong shape and failed, I fixed the test to the real curve. Break: linear blend -> fails, mix 0.16 0.37 0.53 0.66 0.87.
- Pause with music on: bed gain measured by projection of the mixed minus unmixed track onto the raw bed. Under narration about DUCK (0.5), in the pause above 0.85. Break: duck over the full scene -> fails, 0.50 in the pause.
- Pause on last scene: video length = sum of scene_len (pause included) + 1.0 s closing hold, within 0.25 s, last scene still on screen in the pause. Break: last-scene pause dropped from durations -> fails, video 5.67 s against 7.70 s.

## 2026-12-06 The live Gemini client, exercised over HTTP against a local stub

`tests/test_live_client.py`, 9 tests. A stub HTTP server on 127.0.0.1 answers in the Gemini REST shape (script JSON, base64 PCM audio), and `GeminiBackend` reaches it through its real request path. No key is involved and nothing leaves the machine; what it cannot show is Gemini's own wording, voice or quota behaviour.

Covered: the key travels in `x-goog-api-key` and the model in the path; a script is parsed into scenes; a greeting hook is rejected and retried with the reason in the retry prompt; two bad hooks fall back to the narration's opening line; TTS writes mono 16-bit 24 kHz and reports the trimmed duration; caption timing puts every word's start on a voiced frame of that audio; a 429 with `retryDelay: 7s` becomes `QuotaError.retry_after == 7.0` and the "7 second wait" sentence in both languages; a 401 is tried once and reads as a key problem; the whole pipeline (script, voice, video) against the stub produces a real mp4 tagged `gemini`, not `stand-in`.

Breaks, each seen to fail: wav written at 16 kHz (format assertion); `trim_silence` not trimming (2.15 s reported against 1.21 s); HTTP 401 added to `RETRYABLE` (21 calls); caption timing ignoring the speech envelope (the first word starts in silence); the hook retry removed (1 script call, both hook tests fail). My first attempt at that last break left the retry in place and passed - the break was wrong, not the test.

Not covered: a valid key whose account has no TTS model; long narration; Gemini returning audio in a format other than the 24 kHz mono PCM assumed here.

## 2026-12-06 Doc check: the TTS answer is a WAV file, not raw PCM

The stub in `tests/test_live_client.py` was written from the same understanding of Gemini as the client it tests, so it was checked against Google's published reference instead: `ai.google.dev/api/generate-content` (GenerateContentResponse, Candidate, Blob), `ai.google.dev/gemini-api/docs/models/gemini-3.8-flash-tts` and the speech-generation guide, and `google.rpc.RetryInfo` for the 429 body.

Held: `candidates[].content.parts[].text`, `parts[].inlineData.{data,mimeType}`, `generationConfig.responseMimeType`, `responseModalities`, `speechConfig.voiceConfig.prebuiltVoiceConfig.voiceName`, the `x-goog-api-key` header, and a 429 body carrying `details[].retryDelay` ("10s").

Wrong in the client: Gemini 3.8 TTS, the first model in our list, returns a complete WAV file with a RIFF header on a unary `generateContent` call; earlier TTS models return headerless PCM. The client wrapped whatever came back in its own WAV header, so on the default model every scene would have played the 44 header bytes as a click, and `trim_silence` would have taken that click for speech, kept the leading silence and pulled every caption early.

Fixed: `decode_audio()` reads the container when there is one (fmt chunk for rate, channels and width, data chunk for samples), mixes to mono 16-bit, and otherwise takes the rate from `mimeType` (`audio/L16;codec=pcm;rate=16000`) or 24000. `gemini-3.7-flash` does not exist in the docs and was dropped; the list is now newest first.

12 tests in `test_live_client.py`, 3 new: a WAV container is read rather than wrapped again (byte-identical to the raw-PCM path, no click in the first 5 ms), the rate comes from the mime type, a stereo WAV is mixed down. Breaks, each seen to fail: container branch disabled (byte compare differs), rate hardcoded to 24 kHz (written at 24000 Hz), header bytes kept while the fmt chunk is parsed. My own first cut of `decode_audio` read the wrong fmt field and produced "4-bit audio"; the new tests caught that before any break check.

Still not proven: Gemini's real wording and voice, a key whose account has no TTS model, and streaming output (unused here).

## 2026-12-06 Quota mid-run, then Retry: resumes, does not re-bill. And the model list is asked for

Measured through `run_all` with `get_backend()` as the app calls it, against the stub, with the 429 body Google documents (`details[].retryDelay`). Two scenes; the second answers 429 until the test clears it.

- First run: scene 1 voiced once, scene 2 refused, the run stops with `QuotaError` and the wait sentence. The project file on disk has scene 1's audio and `stage: script`.
- Retry, loaded back from that file (the app's resume path): scene 1 is sent to the API 0 times, scene 2 once, and the video renders. So Retry does not re-bill a scene that already voiced.
- Control: with `voice-cache` deleted before the retry, scene 1 is voiced again (1 call). The saving is the cache, not luck, and deleting that folder is what costs a re-voice.
- Breaks, each seen to fail: cache lookup disabled on retry ("the retry voiced scene 1 again 1 times"); the key's own model list ignored (3.8 tried when the key has only 3.6, and listModels asked 0 times).

Model list: `GeminiBackend` now asks `listModels` once per backend and reconciles the hardcoded lists against it (`pick_available`), so a retired or renamed model is dropped by the app instead of costing a 404 on every call. A listing that fails falls back to the seed list rather than refusing to work. Tests: the key's list wins, a failing listing falls back, the listing is asked once per backend.

17 tests in `test_live_client.py`, 234 in the unit suite, all pass.

## 2026-12-06 What the voice cache is keyed on, and the two holes in it

The entry is `sha1(backend:tts-model:voice | exact narration text)`, so an edited line re-voices only itself. Measured: three scenes voiced, one line edited, the retry sends exactly one TTS request and it is the edited text.

Two holes found while proving that:

- The cache tag read `getattr(backend, "model", "")`, and `GeminiBackend` has no `model`, so the tag was empty for real runs: switching the TTS model in Settings replayed the old model's audio from the cache. Fixed with `GeminiBackend.tts_tag`, the model that will answer first. Measured: changing the model re-voices every scene; the break (tag without the model) shows 0 of 2 re-voiced.
- `stage_voice` used a cache only when the caller passed `cache_dir`, and `run_all` was the only place that defaulted it. A direct call (the app's own re-render path, the host) that forgot the argument paid for every scene again. Now the default is `workdir/voice-cache` for every caller. Measured by the control test, which now asserts the first pass left a populated cache before deleting it; the break (no default) fails that assertion.

Breaks, each seen to fail: cache keyed on the scene index instead of the words (0 scenes re-voiced after an edit, so the edit is never heard); the model left out of the tag (0 of 2 re-voiced); no `cache_dir` default (the first pass leaves no cache).

19 tests in `test_live_client.py`, 236 in the unit suite, all pass.

## 2026-12-06 RTL: a nested bracket pair split by a wrapped line

Checked through the real wrapping path (`SceneRenderer._lines`, 9:16 Arabic, bullet size), not only `shape()`: "قاعدة (Notion [Pro] advanced app) يوميًا هنا الآن" wraps into "(Notion [Pro] advanced قاعدة" and "يوميًا app)". The outer `(` stays glued to "Notion" and unmirrored, the inner pair stays whole, the outer closer stays with "app". Seen at 1x in `docs/frames/rtl_split_nested_9x16.png`.

Two tests in `tests/test_rtl_mixed.py` (11 pass). The expected visuals were worked out by hand from UAX #9 before looking at the output. A lone bracket beside Arabic mirrors (`(` shows as `)`), which is rule L4 and what a browser does, so it is asserted as correct rather than treated as a bug.

Break: the split-pair rule disabled makes 2 fail - the older single-pair test and the new nested one. The bracket-and-word count invariant still passes under that break, because mirroring moves a bracket to the other end without changing how many there are; that test is a guard, not proof.

Not covered: a wrap that splits a Latin word itself (the wrapper breaks on spaces, so it cannot), and unbalanced nesting.

## 2026-12-06 The bullet dot sat 0.6 em above its Arabic line

Seen by eye in the split-bracket frame, then measured. The dot was drawn at `yy + 0.35 * size` from the em box top, which is a Latin-tuned constant: Arabic ink sits much lower in its box.

Measured in pixels, dot centre against the first line's ink centre: Arabic 9:16 -0.62 em, English 9:16 -0.32 em. Now the dot is centred on the first line's ink (`text_bbox`): Arabic 9:16 +0.09 em, English 9:16 0.00 em, Arabic 1:1 +0.13 em.

Test: `test_the_bullet_dot_is_centred_on_the_first_line_in_both_languages` over all three aspects, threshold 0.2 em, measured from pixels rather than from the layout numbers. Break (the old fixed offset restored) fails: Arabic 9:16 -0.53 em, 16:9 -0.51 em. Before and after frames: `docs/frames/bullet_dot_before_after.png`.

The layout's bullet tuple is unchanged - the dot's y lives in a parallel `dot_y` list - because my first attempt added a sixth element and broke five pipeline tests that unpack it.

## 2026-12-06 Visual QA: transitions, extremes, cover

A real 4-scene 9:16 Arabic render (hook, calm music, a 1.5 s pause on scene 2), frames pulled from the encoded mp4 at the exact boundaries of all three cuts (-0.05 s, +0.30 s, +0.65 s). The crossfade blends both scenes' text, so at its midpoint both titles are at about 50%; nothing clips and nothing overlaps outside the blend. `docs/frames/qa_transitions.png`.

One scare worth recording: a white-pixel sweep across the first cut (7.40 to 8.40 s) dipped to 2419 at 7.85 s, which looked like a blank moment. It was my threshold (>190) missing text drawn at 70% alpha during the blend, not a blank frame. Measured rather than assumed.

Extremes: longest Arabic title (8 words) with three long bullets, shortest (one word, one bullet) and a long English title, at 9:16, 16:9 and 1:1. Nothing clips, overlaps or leaves the margins, and the title gives up size before the bullets do, as intended. `docs/frames/qa_extremes.png`.

Cover: the 9:16 cover of the same project, title in three centred lines with the accent rule under its ink, inside the margins. No defect. `docs/frames/qa_cover_916.png`.

Class check after the bullet-dot fix: every remaining `size * k` in `render.py` and `cover.py` is a gap, a line advance, a radius or a dot size, not a placement of ink from the em box. The title block already measured its ink with `text_bbox`. The dot was the only one.

## 2026-12-06 A transition showed two scenes of text at once

Seen in the transition frames: at +0.30 s on the zoom and wipe cuts, two titles sat in the same place at half opacity, roughly eighteen frames per cut. Nothing clipped, which is exactly why the geometry tests were happy.

Measured with per-scene masks (pixels in the outgoing title's ink but not the incoming's, and the reverse). Before: at p=0.35 both sides are lit (outgoing 116, incoming 58), at p=0.5 outgoing 80, incoming 122. After: one side sits at background (about 21) at every sample.

Fix: `frame()` takes `text_alpha`, which scales every word on the frame (title, accent rule, bullet dots and text, captions) and nothing else. During a transition the outgoing words fade out over the first half and the incoming words in over the second, while the background still crossfades. A slide never draws the outgoing frame at all, so its words keep full strength and travel with the frame instead of popping in at the midpoint.

Test: `test_a_transition_never_shows_two_scenes_of_text_at_once`, sampled at p = 0.2, 0.35, 0.5, 0.65, 0.8. Break (both scenes blended again) fails at p=0.35 with outgoing 116, incoming 58. Frames: `docs/frames/qa_transition_text.png`.

Suite: 155 tests across the rendering-facing files (pipeline, caption bounds, frame geometry, widths, ui) pass. The full unit suite did not finish inside the 115 s call limit this time - it reached 100% but the summary never arrived - so it is unverified as a whole for this chunk.

## 2026-12-06 The test suite outgrew the call limit; it does not hang

The full suite stopped returning its summary inside the 115 s call limit, which looks like a hang. Measured instead of assumed, by running it in three parts and timing each against the shell clock:

- caption_bounds, cover, errors, frame_geometry, gemini, hook, host: 89 tests, 65 s (host 29 s, cover 14 s)
- live_client, music, publish, rtl_mixed, scheduler, timing, ui, widths: 160 tests, 89 s (music 40 s, timing 15 s, live_client 20 s)
- pipeline: 30 tests, 37 s

279 tests, about 191 s. Each part's shell time was within a second of pytest's own time, so the process exits promptly after the last test: it is length, not a hang. The earlier "reached 100% with no summary" was a run killed mid-file with a few tests left, not a suite that never returns.

The splits are now the documented way to run it, because a suite nobody can finish is a suite nobody runs. The three slowest single tests are `test_host_roundtrip` and `test_client` (14.6 s each, both render a video), the music-in-the-mp4 test (39.7 s: three renders, one per mood) and `test_parallel_render_matches_serial` (16.8 s).

## 2026-12-06 - the transition cuts the words at the midpoint instead of fading them

`_handover(p)` returns 1 before the midpoint and 0 at and after it; `frame()` gets `text_alpha=1-h` for the
incoming scene and `text_alpha=h` for the outgoing one, so exactly one scene's words are drawn at any point
in a crossfade. Measured on a two-scene 9:16 Arabic project, opacity of each scene's own title read against
its own base level, frames at 30 fps over a 0.6 s transition (19 frames, p = 0 to 1):

    outgoing: 1.00 0.91 0.76 0.63 0.52 0.42 0.34 0.27 0.21 0.16 0.11 0.09 0.07 ...
    incoming: 0.02 0.02 0.01 ... 0.00 | 0.59 0.69 0.79 0.89 0.92 0.98 0.99

The hold-then-drop ease was built and measured first and rejected: 6 outgoing and 8 incoming frames below
half opacity, worse than the even fade, because the blend's own dilution multiplies the text alpha.

The count the words-in-blend story hides: the outgoing words are below half opacity for 8 frames, and not
because of their own alpha - the background mix follows `render.ease`, which is front-loaded (it is at 0.66
by p=0.2), so the outgoing scene owns only a third of the frame by then. The background is still moving at
the frame where the outgoing words hit zero (band mean 31 -> 15 across the transition, 17 at the midpoint),
which is why the cut reads as an edit and not as a jump. The incoming words arrive at 0.59 of full and ramp
up, because the blend dilutes them the same way.

So: no frame-level alpha scheme can hold the words near full during this crossfade. The fix is to composite
the text layer over the blended background (blend the two backgrounds, then draw the outgoing words at full
strength and cut them at the midpoint, drawing the incoming words at full strength after it). Next chunk.

Test: `tests/test_timing.py::test_a_transition_never_shows_two_scenes_of_text_at_once` now measures each
region against its own settled-frame floor and asserts the incoming words are absent before the midpoint
and the outgoing words absent after it. An even-fade break was applied to `_handover` and the test failed,
so the net catches the defect it was written for. The first version of this test passed that break (an
absolute pixel threshold sat above the diluted levels) - it was too loose and was replaced.

## 2026-12-06 - the words are composited over the blended backgrounds, and the dissolve has its own curve

The crossfade no longer blends two finished frames. `SceneRenderer.frame()` gained `base=` (draw this
scene's overlays on an image the caller already mixed, skipping its own background) and `bg_only=` (return
just the background and its motion, no words, bars, logo or captions). `_frame_bytes` now renders both
backgrounds, mixes them, and then draws one scene's words on the result at full strength: the outgoing
scene's until the midpoint, the incoming scene's after it. `blend()` no longer eases its own mix; the caller
passes the curve.

Why alpha could not do it: the mix curve was `render.ease`, a cubic ease-out, so the background was 87% of
the way across by the midpoint. The outgoing scene therefore owned only a third of the frame at p=0.2 and
its white words came out at a third strength, whatever their own alpha said. Measured on a two-scene 9:16
Arabic project, opacity of each scene's title read against its own base, per frame at 30 fps:

    before (words faded, background on ease):  out 1.00 0.91 0.76 0.63 0.52 0.42 0.34 0.27 0.21 0.16 0.11
    after  (words composited, background on mix_ease):
        p   0.00 0.06 0.11 0.17 0.22 0.28 0.33 0.39 0.44 0.50 | 0.56 0.61 0.67 0.72 0.78 0.83 0.89 1.00
        out 0.98 0.98 0.98 0.97 0.97 0.98 0.98 0.99 1.00 1.00 | 0.09 0.06 0.04 0.02 0.02 0.00 0.00 0.00
        in  0.00 0.00 0.00 0.00 0.00 0.00 0.00 0.00 0.00 0.00 | 0.61 0.70 0.79 0.89 0.91 0.97 0.98 0.98

Frames below half opacity: none on either side, against eight on the outgoing side before. The incoming
words arrive at 0.61 and reach 0.98 by p=0.83 because the scene's own title entrance (slide up + fade in
over 0.6 s) is still running at the cut; that is by design, not blend dilution.

The cut lands on a moving background: the title-band background mean runs 31 -> 25 at the midpoint -> 15 at
the end, still changing for several frames after the words change over. That is the case where a hard
change of words is invisible, and it is now true of both sides of the handover.

`render.mix_ease` (smoothstep) is new and is the curve the dissolve uses. `render.ease` stays as it was for
the things it was written for: the title's entrance and the staggered bullet entrance. Measured mix off a
background patch at five points of the transition: 0.08 0.32 0.53 0.73 0.94 against mix_ease 0.07 0.26 0.50
0.74 0.93, and 0.47 at the midpoint, so the dissolve is symmetric instead of front-loaded. `ease` at the
midpoint is 0.875, which is where the old curve's problem came from.

Tests. `tests/test_timing.py`, 9 tests:
- `test_a_transition_never_shows_two_scenes_of_text_at_once` now asserts the outgoing words hold above 0.9
  of full for the whole first half and are absent after the cut, and the incoming words absent before it
  and rising after. Breaking the code back to whole-frame blending fails the first assertion on its own
  ("at p=0.25 the outgoing words are at 0.82 of full"), so the structural check discriminates.
- `test_a_slide_keeps_both_scenes_words_at_full_strength` is the regression guard for the path the
  crossfade rebuild could have broken: at the midpoint of a slide each visible half of the frame is
  compared to the plain frame it was pasted from, measured on the titles' own ink. Breaking it by fading
  the incoming words fails with an ink difference of 95.6. An earlier version of this test compared
  region-wide means, which diluted a 46%-opacity title into 0.7 and passed - a mean over a whole frame is
  not a measurement of text.
- `test_the_crossfade_follows_the_mix_curve_between_the_two_scenes` asserts the mix against `mix_ease` and
  that it is near half at the midpoint; it was asserting `ease` before, which locked in the wrong curve.

Suite: 89 + 161 + 30 = 280 unit tests pass, in the three parts below. The browser suite was not run: this
change touches the video renderer only, no app or UI code.

Frame: `docs/frames/qa_transition_composite.png`, seven frames of one fade at p = 0.10, 0.25, 0.45, 0.50,
0.55, 0.75, 0.90. Inspected: one title on screen at every point, at full white, no ghost of the other, the
background moving through the whole strip.

## 2026-12-06 - pause state, and the 16:9 and 1:1 covers

Pause state, a two-scene 9:16 Arabic project with a 1.5 s pause on scene 1, four frames pulled from
`_frame_bytes` at the exact marks: 0.1 s before the pause, 0.2 s and 1.2 s inside it, and 0.1 s before the
next scene. Title ink counted in the title band: 7419, 7420, 7416, 7415 - flat to within 5 pixels, so the
title holds at full strength through the pause and does not fade or drift. The background keeps drifting
through the pause (the circles move between the four frames) and the caption stays up. Silence during the
pause is already covered by `test_the_pause_is_silent`.

Covers at the two aspects that had never been checked, AR and EN, same project title, ink measured inside
the frame and contrast measured in WCAG relative luminance against the background beside the title:

    ar 16:9 1280x720  ink margins L 0.10 T 0.40 R 0.10 B 0.44  contrast 15.5:1
    ar 1:1  1024x1024 ink margins L 0.15 T 0.31 R 0.15 B 0.35  contrast 15.7:1
    en 16:9 1280x720  ink margins L 0.18 T 0.32 R 0.17 B 0.36  contrast 15.7:1
    en 1:1  1024x1024 ink margins L 0.15 T 0.23 R 0.15 B 0.27  contrast 15.9:1

No ink reaches the frame edge at either aspect, so nothing clips, and the lowest contrast is 15.5:1, above
the 7:1 the cover test asks for. The Arabic 16:9 title fits on one line; 1:1 breaks it into two; the English
title wraps to two lines at 16:9 and three at 1:1, all centred over the rule.

Frames: `docs/frames/qa_pause_state.png` (four pause frames) and `docs/frames/qa_cover_16x9_1x1.png` (the
four covers). Inspected: the title identical and full white in all four pause frames; in the covers, the
title, the accent rule beneath it, and the wrap points, with no clipping and no line running past the rule.

## 2026-12-06 - the bottom band across the text cut: progress line, audio bars, logo

Same two-scene 9:16 Arabic fade, this time with a logo set (a white rounded square, so a doubled or faded
logo would be obvious), frames at p = 0.48, 0.50, 0.52, 0.56, i.e. either side of the cut.

Progress line (last six rows). One instance, not two, and its width is continuous: 95 px at p = 0.48, 0.50
and 0.52, 97 px at 0.56 - two pixels for the time that passed, no jump. Its colour is the drawn scene's
accent: (255, 196, 61) before the cut and (255, 120, 90) after it, the same yellow-to-coral change the rule
under the title makes at the same frame. So it is the accent, consistent with the title's rule, not a stray.

Audio bars (the layout's bar band). 0 pixels above threshold before the cut, 1987 after it: 28 stubs, six
pixels tall, in the accent at alpha 90. They are the drawn scene's bars and only the drawn scene's, so the
outgoing half has none. This is the one element that changes by appearing rather than by being redrawn, and
it is the same instant the scene's words, rule and accent change - the narration they react to starts there
too. At crop scale they are not visible by eye; the number above is how I know they are there. If a
continuous bar band matters, drawing the outgoing scene's own bars in the first half is a one-line change;
in this project its levels at the end of its narration are also zero, so it would look identical.

Logo (top left, because the project is Arabic). Drawn once, at full strength, on both sides of the cut:
measured on the logo's own ink, the composited frame matches a plain frame of the incoming scene to 1.0
level mean and 3.0 max at every p. Nothing doubles and nothing fades - which is a real improvement, since
before this change both scenes' frames were blended and the logo was in both.

Frame: `docs/frames/qa_transition_bars_logo.png`, four frames of the bar band and four of the logo corner.
Inspected: one identical logo at full white in all four; the bar band empty-looking before the cut and
carrying faint stubs after it; the background continuing underneath both.

## 2026-12-06 - balanced line breaks, and the audio bars follow the narration, not the scene

Line breaking. `_lines` used to fill each line greedily and leave the remainder on the last one, so the
English cover read "Fewer tools, ship" / "early" at 16:9 and "Fewer" / "tools, ship" / "early" at 1:1 - a
verb split from its adverb, one word alone on the last line. `_balanced` now enumerates the breaks, keeps
the fewest lines that fit, and within that count minimises the widest line, rejecting any split whose last
line is under half the widest unless nothing else fits. `_lines` also lets the font give up a little size
to buy a line: "Fewer tools," was 607 px against a 604 px limit at 9:16, and losing one percent of size is
a better trade than three lines with one word on the first.

Ink widths of every line, measured on the finished cover (px, against the 0.84 x width limit):

    en 16:9  1 line  [1052]                limit 1075   (was "Fewer tools, ship" / "early")
    en 9:16  2 lines [600, 483]            limit  604   (size 99, one percent down to buy the line)
    en 1:1   2 lines [853, 687]            limit  860   (was three lines)
    ar 16:9  1 line  [1041]                limit 1075
    ar 9:16  2 lines [514, 501]            limit  604
    ar 1:1   2 lines [735, 716]            limit  860

The Arabic had no widow at any aspect - its lines were already close to equal - but it is measured now, so
a future change that breaks it fails rather than being spotted by eye.

Tests, `tests/test_wrap.py`, 7 tests: three titles per language at 16:9, 9:16 and 1:1, asserting that the
last line of a multi-line title is at least half the widest, measured on the image's ink bands rather than
on the font's own metrics. Plus one test that reconstructs the greedy break and asserts it *does* produce a
widow ("Fewer tools, ship" / "early"), so the net is known to catch the defect it was written for.

Audio bars. They were drawn from the drawn scene's own narration (`spectrum_bars(g["audio"][i], ...)`), so
with a voice still sounding across a cut the bars were dead in the first half and alive in the second.
`_init_worker` now lays every scene's narration on one timeline (`voice`) and `_frame_bytes` draws the bars
from that track, on both sides of the cut. Measured in the bar band, pixels above threshold:

    nothing sounding:      p=0.25 1987   p=0.75 1987     (resting stubs, equal on both sides)
    a tone across the cut: p=0.25 18692  p=0.75 13918    (alive on both sides; the difference is the tone's
                                                          own level at those two moments and the two scenes'
                                                          slightly different bar bands)

Test: `test_the_audio_bars_follow_what_is_sounding_not_which_scene_is_drawn` in tests/test_timing.py. It
injects a tone across the cut and asserts the bars are up on both sides and within 35% of each other, then
that the untouched project shows the same resting count on both sides. With bars taken from the scene, the
first half reads 0 and this fails.

Suite: 96 + 162 + 30 = 288 unit tests pass in the three parts.

Frame: `docs/frames/qa_cover_wrap_before_after.png`, the greedy break reconstructed next to the new cover
for the English title at 16:9 and 1:1. Inspected: the old two- and three-line splits with "early" alone,
against the new single line at 16:9 and the two even lines at 1:1, each with the rule under the widest line.

## 2026-12-06 - 4:5, and the bars test tightened to an exact check

4:5 is now an export aspect: `ASPECTS["4:5"] = (1080, 1350)`, in the aspect dropdown, in the publish
ratio map, and in the aspect lists of Instagram, Facebook, Threads, X, LinkedIn and Pinterest. Every cover
test that parametrises over `list(ASPECTS)` covers it, including the picture-backdrop contrast test, which
used to name only 9:16 and 16:9 and now runs over all four.

Measured at 4:5, ink widths per line against the 0.84 x 907 px limit, and the title's contrast against the
background beside its ink in WCAG relative luminance:

    en "Fewer tools, ship early"   2 lines [880, 718]  margins L0.10 T0.36 R0.09 B0.39  contrast 15.6:1
    en long title                  4 lines [701, 660, 633, 764]                        contrast 15.9:1
    ar "قلل الأدوات وانشر مبكرًا"  2 lines [765, 741]  margins L0.15 T0.35 R0.15 B0.38  contrast 15.6:1
    ar long title                  3 lines [772, 373, 689]                             contrast 15.8:1

No ink within 9% of an edge, no widow, and contrast well above the 7:1 the cover test asks for.

The audio-bars test was a 35% tolerance, which could have hidden a real difference. It is now exact: at each
frame the tallest bar drawn must equal `6 + v * mh` within two pixels, where v is the shared track's level
at that frame and mh the drawn scene's bar height, and with a tone across the cut the bars must stand more
than half of mh on both sides. Breaking it back to the drawn scene's own bars fails with "p=0.25: bars
drawn 0 px, the track says 6 px".

Correction to what I reported before: the bar *band* is per-scene, and legitimately so - it belongs to the
drawn scene's layout like the title and the rule, and its baseline sits at 707 px in scene 0 and 702 px in
scene 1, with the bar height mh identical at 204 px in both. But the 26% difference in bar ink between the
two frames was not the band: it is the tone's own level at those two moments (bars mean 0.277 at p=0.25
against 0.170 at p=0.75), because `spectrum_bars` normalises each window. The level is shared; the geometry
moves with the scene.

Suite: 306 unit tests pass (55 + 135 + 57 + 40 + 19 across five runs, all of tests/ except tests/browser,
which was not run because this change touches the renderer and the aspect list, not the UI's behaviour
beyond one dropdown option).

## 2026-12-06 - 2:3, for the standard Pin

2:3 is now an export aspect: `ASPECTS["2:3"] = (1000, 1500)`, in the aspect dropdown, in the publish
ratio map, and in the aspect lists of Pinterest and X only. Pinterest's own product specs recommend a
vertical 2:3 for Pins and give the standard Pin as 1000x1500; X's creative specs list 2:3 at 1080x1620.
Instagram's documented range is 4:5 to 1.91:1, so 2:3 is outside it; Threads recommends 9:16 and does not
name 2:3; Facebook and LinkedIn stay unsourced and unchanged.

The cover tests that parametrise over `list(ASPECTS)` now cover five aspects, including the widow test
(5 aspects x 3 titles x 2 languages = 30 cases) and the picture-backdrop contrast test.

Measured at 2:3 (1000x1500), ink widths per line against the 0.84 x 840 px limit, margins as a fraction of
the frame, and the title's contrast against the background beside its ink in WCAG relative luminance:

    en "Fewer tools, ship early"   2 lines [815, 666]        margins L0.10 T0.38 R0.09 B0.41  contrast 15.8:1
    en "How I stopped rewriting..." 4 lines [652, 615, 588, 710]  margins L0.15 T0.26 R0.14 B0.28  contrast 16.0:1
    en "The quiet power of..."     4 lines [806, 520, 523, 587]                           contrast 15.9:1
    ar "قلل الأدوات وانشر مبكرًا"  2 lines [709, 685]        margins L0.14 T0.37 R0.15 B0.40  contrast 15.8:1
    ar long title                  3 lines [716, 346, 640]    margins L0.14 T0.31 R0.14 B0.34  contrast 15.9:1
    ar "كيف توقفت عن..."           3 lines [727, 829, 752]    margins L0.09 T0.32 R0.09 B0.35  contrast 15.9:1

No widow (every last line is at least half the widest), no ink closer than 9% to an edge, and contrast far
above the 7:1 the cover test asks for.

One thing seen by eye and then measured: the Arabic long title at 2:3 breaks 716 / 346 / 640, so the middle
line is a short word with air on both sides of it. It is not a widow by the rule, and the balanced wrap is
already choosing the narrowest widest line among every split that fits: the only better-looking break is two
lines, `القوة الهادئة للنشر` over `يوم الجمعة`, and that needs 986 px at the current size against the 840 px
limit. Measuring the font down to find where it would fit: two lines still do not fit at 0.84 of the base
size and only fit at about 0.78, an 11% shrink for the whole cover. So the hole is the width limit and the
word lengths, not a broken break, and I left the type size alone rather than trade it silently.

Correction to my own reasoning, which the reviewer caught: I wrote that anything taller than 2:3 gets cut in
feeds and then kept 4:5 for Pinterest. 4:5 is 0.8 and 2:3 is 0.667, so 4:5 is the wider and shorter of the
two; 9:16 is what a 2:3 crop would cut. Keeping 4:5 was right, the sentence explaining it was wrong.

Suite: 333 unit tests pass (121 + 128 + 54 + 30 across four runs, all of tests/ except tests/browser, which
was not run because this change touches the renderer, the publish ratio map, the platform aspect lists and
one dropdown option, not UI behaviour).

Frames: `docs/frames/qa_cover_2x3.png` (English and Arabic short titles at 2:3) and
`docs/frames/qa_cover_2x3_long.png` (the Arabic long title beside the English one). Inspected: both short
covers set two lines with the rule under the wider line, the long covers set four and three lines with the
rule centred on the block, the Arabic letters joined and shaped correctly, and no line touching an edge.

## 2026-12-06 - the wrap minimises spread, not the widest line; a real photograph; the key's one home

**The break objective.** `_balanced` kept the split with the narrowest widest line, which has no opinion
about a short line in the middle. The Arabic long title at 2:3 came out 716 / 346 / 640: a two-word stub
floating between air on both sides. It now scores a split by its spread (widest minus narrowest) and rejects
a short interior line outright (an interior line under 0.6 of the widest is a hole, not a rag), with the
widow rule and "fewest lines that fit" unchanged. Measured on the finished covers:

    ar long, 2:3   before 716 / 346 / 640  (spread 370)   after 716 / 575 / 402  (spread 314)
    ar long, 9:16                                          after 513 / 410 / 287
    ar long, 1:1                                           after 731 / 587 / 411
    ar long, 4:5                                           after 772 / 621 / 433
    ar long, 16:9                                          after 513 / 730 (two lines, no middle to be short)

No aspect now has a short interior line. At 9:16, 1:1, 4:5 and 2:3 the last line sits at about 0.56 of the
widest, above the widow threshold but not even: no three-line split of those five words fits the width with
the last line closer than that, so this is the best available rag rather than a leftover. Only 2:3 has a
before number because that is the case that was measured before the change.

**The font bound.** A title may now give up at most 8% of its size (`MAX_BALANCE_SHRINK`) for a better
break, and it logs a warning when it has to go past that to stay inside the frame. The warning fires on the
long English title ("How I stopped rewriting the same paragraph"): 17-18% at 9:16, 1:1, 4:5 and 2:3. That
shrink is not new - the old code did the same thing silently - but it is now visible, which is the point:
it is the frame width and the four-line ceiling, not the break.

**The measuring instrument had a bug of its own.** `ink_lines` split a line whenever ink was interrupted by
more than 3 rows, and the dot under the Arabic jeem sits 10 rows below the letter body, so it invented a
fourth band 19 px wide and the tests would have read that as a very short last line. A band that is much
shorter than the one above it and close to it is now a dot, not a line. This is the fourth time an
instrument has produced a false reading in this project; every one of them was caught by looking at the
frame.

**LinkedIn, from its own documentation.** `https://www.linkedin.com/help/linkedin/answer/a424737` ("Video ads
advertising specifications", last updated 4 months ago) lists 16:9, 1:1, 4:5 (marked as the recommended
ratio, 720x900) and 9:16. LinkedIn's aspect list was missing 4:5 and now has it. 2:3 is not in that table, so
it stays out. This closes the LinkedIn gap that had been left as unsourced.

**A real photograph instead of a synthetic backdrop.** `tests/fixtures/sky_silhouette.jpg` is a CC0
photograph (own work by Commons user Gkm563, sunset sky over a Bangkok high-rise silhouette, 1000x1334,
150 KB) with a blown sky above a dark subject in one frame. The new test asserts the fixture still carries
both extremes, then measures contrast per glyph: for every ink pixel, the brightest background pixel within
one pixel of it. Result at all five aspects, both languages: worst local background luminance 0.024-0.026,
contrast 13.8-14.1:1, against the 7:1 the synthetic tests ask for.

Two false readings on the way to that number, both worth writing down. The photograph's own blown sky is
white, so reading the ink off the real cover counted sky as letters: the ink mask is now taken from the same
title rendered over a black frame, where only the glyphs can be white. Then the letter's own antialiased edge
was counted as background and the frame read 3.4:1 while the median in the same band read 18.9:1; with the
mask taken at any coverage at all (>=24, not >=128) the same frame reads 14:1. The panel is fine; the
instrument was wrong twice.

**A cover with no title no longer crashes.** `render_cover` raised on `rows.min()` when the title was empty,
so blanking the title field would have killed the cover render. It now draws the picture, the edge darkening
and the logo and returns.

**Where the key lives.** Nothing under `gexocreator/` ever copied a secret out of a password store: the
leftover decrypted file came from an agent command, driven by a stale line in a wake prompt. That line is
gone. `tests/test_secrets.py` now holds the line in code: no module may reference a credential store, the
key is stored 0600 in the app's own store, it travels in the `x-goog-api-key` header and never in a URL, it
appears in no log record, and a failed call does not echo it back in the error message.

Suite: 347 tests pass (84 + 179 + 54 + 30 across four runs, all of tests/ except tests/browser, which was
not run because nothing here touches the UI's behaviour beyond the aspect dropdown).

## 2026-12-06 - a break may not split a phrase; the photograph keeps its brightness

**The regression first.** The spread rule shipped a break that was wrong rather than ugly: the Arabic long
title at 2:3 read القوة الهادئة / للنشر يوم / الجمعة, and "للنشر يوم" says nothing on its own. A break that
ends a line on a word the next line needs is now refused, in both languages (`bound_break`):

- English: of, the, a, an, and, or, to, in, for, with, on, at, by, from, as, but, nor, than, that, which.
- Arabic: prepositions, conjunctions and single-letter particles (في من إلى على عن مع و أو ثم لكن بل لا ما
  أن إن قد لم لن هذا هذه ذلك تلك التي الذي كل بين عند, and any single-letter word), plus the idafa case: a bare
  noun followed by a definite one is one construct, so "يوم" + "الجمعة" cannot be split.

The refusal is a gate across every line count, not a preference inside one: the fewest lines win among the
phrase-safe splits, and only a title with no phrase-safe split at all falls back to one that splits a phrase.
Measured on the finished covers, five aspects, both languages:

    ar long 2:3   before 716 / 575 / 402 (splits يوم from الجمعة)   after 281 / 781 / 640
                  = القوة / الهادئة للنشر / يوم الجمعة
    ar long 9:16  201 / 559 / 456
    ar long 1:1   287 / 796 / 654
    ar long 4:5   303 / 842 / 689
    ar long 16:9  513 / 730 (two lines)

The first line is one word now. A short first line is a normal typographic shape; a middle stub that splits a
phrase is not, and this is the trade the rule makes deliberately. Frame: `docs/frames/qa_cover_2x3_phrase_safe.png`.

No multi-word term list exists in the project, so the third part of the rule (never break inside a known
term) is not implemented. Inventing a list would be a remembered fact in the source; it needs a source or a
user-made list.

**A bug the new gate exposed.** When no split fits at all, `_balanced` hands the caller the narrowest widest
line so the shrink step has something to shrink against. That number was being read from the dict of splits
that fit, which is empty in exactly that case, so the caller dropped to greedy at full size: the long English
title came out as eight lines at 1:1, 1487 px of text in a 1024 px frame, with the accent bar drawn through
the middle of it. The existing bar-gap test caught it (gap -77 px). Fixed by reading the fallback from the
all-splits dict.

**The photograph.** The panel took a real photograph's mean from 82 to 41 and its sky from 40 to 6, buying
14:1 of contrast where 7:1 is the ask. The surplus was paid for out of the picture. The flat 78% panel is
gone: the darkening is now a gradient centred on the words (`TITLE_PEAK = 0.58` behind the ink, fading to
nothing over `TITLE_FALL = 0.9` font sizes), and the edge vignette drops from 43% to 19% alpha. Measured on
the same CC0 photograph, five aspects, both languages:

    ink contrast        10.1 - 11.0 : 1   (was 13.8 - 14.1 : 1)
    frame mean          89 - 92% of the same frame without a title   (was about 51%)
    bright pixels (p90) 71 - 88% of the same frame without a title

The real-photo test now asserts both halves of that trade: the ink holds at least 7:1, the frame keeps at
least 80% of its mean brightness, and at least 65% of its bright pixels. A cover that passes the contrast
by turning the picture black now fails. Frame: `docs/frames/qa_cover_photo_gradient.png`.

**A blank title.** `render_cover` used to raise on `rows.min()` when the title was empty. Tests now cover
"", "   " and a tab-and-newline title at 16:9 and 9:16, and assert the frame is not a flat colour.

Suite: 288 tests pass in three runs (84 wrap+cover, 169 frame geometry/caption bounds/ui/publish, 35
pipeline/errors/gemini). The rest of tests/ was green in the previous chunk and is not touched by this
change, but it has not been re-run since it: live_client, music, rtl_mixed, scheduler, timing, widths, host,
hook, secrets. Re-run them in the next chunk before trusting the total.

## 2026-12-06 - the darkening has no edge (follow-up to the gradient)

The first gradient was flat inside a rectangle and decayed outside it. The rectangle's own edges showed
against the photograph as a box of darkening - visible in the frame, invisible to a contrast test. The
profile is now separable and smooth on both axes: a smoothstep shoulder (`TITLE_SHOULDER = 0.35`) that is
zero-slope at both ends, `TITLE_PEAK = 0.72`, so the treatment has no boundary anywhere in the frame, only a
slope. Contrast and brightness after the change: 9.7-10.7:1 at 16:9, 11.8-12.6:1 at 9:16 and 2:3, frame
mean 83-90% of the same frame without a title.

New test: a flat mid-grey photo, letters and their shadows excluded by a 15 px band, then no step between
neighbouring pixels may exceed 3 levels. The smoothstep profile reads 1. Frame:
`docs/frames/qa_cover_photo_seamless.png`.

That first test catches a hard edge and nothing finer: both profiles read 1 level per pixel along a scan
line, because the kink is in the second difference and the rendered alpha is quantised to 1/255. So the
profile is now measured before compositing, through `title_darkening()`, where it is a float array: the
second difference along a row and a column must stay under 0.0015. Measured: smoothstep 0.0002 across and
0.0007 down; the flat-inside-a-rectangle profile 0.0073, which is 10 to 40 times larger. Proved by putting
the rectangle back: the test fails with "the darkening has a slope jump: second difference 0.00733 across,
0.00733 down", and the test also asserts the old profile is at least 5x the new one, so it cannot pass by
being blind.

## 2026-12-06 - walking it as a first-time user: the button that did nothing

Walked the app the way somebody who has never seen it would: an empty data folder, the real web
build in Chrome, at 360x800 and at 1440x900, tapping only what the screen offers.

The first place I had to guess was the form's own primary button. With the idea box empty, pressing
Generate video did nothing at all: no message, no focus, no project on disk, the identical screen
for the 84 seconds I waited. The handler began with a silent return when the idea was empty, and
nothing on the form said the idea was required. A dead button and a slow button look the same to a
person.

Fixed: a hint line under the box ("One line is enough, for example: 3 tips for saving money..."),
an inline warning plus focus on the field when Generate is pressed empty, and the same sentence as a
snackbar lifted above the navigation bar, so it is readable at any scroll position. AR strings added.

Measured: at 360 the warning is on screen after the press (inline at the top of the form, snackbar
above the nav) and no project file is written; typing into the field clears it. At 1440 the same,
with the button and the warning both visible without scrolling.

Tests: tests/browser/test_first_run.py starts from an empty folder instead of a seeded project,
presses the button, and fails with the screen's own text if it says nothing; a second test types an
idea and requires the warning to go. Both fail on the old handler and pass on the new one.
Suite after the change: 262 passed (test_ui 112, cover 59, music/rtl/scheduler/timing/widths/live 54,
wrap/secrets 35, browser first-run 2). test_frame_geometry, test_pipeline and test_publish were not
re-run in this pass; the diff touches no rendering code and they were green at b40bc14.

## 2026-12-06 - one message beside the field, and a form that fits a 360px phone

Follow-up to the block above, on the review that the fix said the same sentence twice.

At 1440 the warning was on the screen twice: inline beside the field and again in the snackbar at the
bottom. At 360 it was worse: the snackbar sat on top of the Generate button the message tells you to
press, while the field it named was above the fold. Two copies is clutter, and a message covering the
control it names is a worse defect than the one it was fixing.

Now: one line under the idea box does both jobs, grey while it is telling you what to type and red
when it is telling you why nothing happened. No snackbar. On an empty press the form scrolls back to
the field and the cursor lands in it. The phone layout puts two controls to a row, and the long
"Informative" label keeps a 200px box because at 150 it was clipped to "Informativ" by its own frame.

Measured at 360x800, after pressing Generate on an empty form: idea field y 81-159, warning line
y 161-195, Generate button y 539-571, viewport 800, no scroller (the form fits, scrollHeight equals
clientHeight), and a hit test at the button's centre lands on the button itself. At 1440x900 the same
three are on screen with the button at y 522-554. Both widths: no project file written.

Two things in that frame were wrong and are fixed, measured rather than eyeballed: the Tone box kept
a fixed 200px width inside a two-column grid and ended at an x that lined up with nothing (24..223
against a right column ending at 333). It spans both columns now, so its right edge lands on 333,
the same edge as Music volume. The warning wrapped to a second line carrying one word ("money"); it
is short enough to sit on one line at 360, and the first-run test now fails if its box is taller
than one line. Measured on the 360 frame: Content language 24..173, Aspect ratio 184..333, Tone
24..333, Music 24..173, Music volume 184..333, warning ink rows 166..178 (one line).

Tests: tests/browser/test_first_run.py gained a 360x800 test that asserts the field, the warning and
the button are each fully inside the viewport, that the warning box does not overlap the button box,
and that a hit test at the button's centre lands on the button, which is the check that catches a
snackbar or a bar drawn over the control it names. Browser screens 8 passed, first-run 3 passed,
test_ui plus test_widths 88 passed.

## 2026-12-06 - the next walk: what the clock does

Kept walking past the fixed form, in demo mode, 360x800: typed an idea, pressed Generate, watched
the render (progress 11 to 84 percent in about 45 seconds, then the project screen).

The next place I had to guess was the publish screen. A time field sits under the caption reading
"Publish at 2026-12-06 10:05", and nothing on the screen says what it belongs to or whether anything
is already scheduled. The control that uses it was a bare clock icon, repeated down eleven platform
rows with no label, and the field sat on the same row as "Edit scenes", so it read as belonging to
that instead.

Fixed, no behaviour change: the clock is a labelled Schedule button on every row, and the time field
now sits directly above the platform list under one line of its own ("Set a time, then press Schedule
below."). Both languages.

Measured on the 360 frame: each platform row reads name, status, then Schedule and Export pack as
words. The help line is one line at 360; its first draft wrapped and left "want." alone on the second
line, which is the same single-word break the warning line had, so it was shortened.

That row was fixed in 890bf6b: the status now states the state it is in - "Linked" or "Not linked" for a
direct-publish platform, "Manual only" otherwise - so a row whose only route is Link account no longer
promises "Direct publish" beside an Export button. Read off gexocreator/ui/app.py, where the status line is
built from the same `linked` flag that chooses the row's primary button, and the comment above it says why.
(Recorded here on 2026-12-14: this line had been claiming an open defect for eight days after it was fixed,
which is the same fault the app work keeps finding - a record that outlives the thing it describes.)

Tests after the change: test_publish 22 passed, browser screens (publish) 2 passed, first-run 3 passed.

## 2026-12-06 - one order on every platform row

The platform list had five rows in four different arrangements: Schedule at the left edge in one row
and in the middle in another, Export pack dropping to a second line in exactly one row (Bluesky,
because Link account was inserted in front of the pair), and the optional Render button pushing the
pair down in two more. Scanning eleven rows, a person cannot learn where the main action is.

Now every row ends with the same two controls in the same places, Schedule then the publish or export
action, and the optional actions (Render a variant, Link account) sit on their own line above that
pair. Row height still differs; the position of the primary action does not.

The repeated play triangle is gone from every row. Eleven identical icons distinguished nothing, and
drawing a mark for each platform would claim brand assets we do not have. The name is the identifier.

The status line now describes what the row does right now, not what it would do once linked: an
unlinked direct-publish platform reads "Not linked - Export only", and "Linked - Direct publish"
appears only when it is true. An export-only platform reads "Export pack".

Measured on the 360 frame: in all five rows the clock icon starts at x 41, the word Schedule at 66,
and the Export pack button spans 144..266, identical row to row, with Render and Link account above
that pair where present. On the wide
layout the same three controls sit right-aligned in the same order.

Tests after the change: test_publish 22 passed, browser screens (publish) 2 passed, first-run 3 passed.

## 2026-12-06 - the video row, one content column, and a status that states the state

Three things off the wide and phone frames of the publish screen.

The video row showed a raw file path. The path in the frames (/tmp/w8/projects/...) was the throwaway
GEXO_HOME the walk boots with, not where the app ships: config.py line 5 is
`HOME = os.environ.get("GEXO_HOME") or os.path.join(os.path.expanduser("~"), ".gexocreator")`, so a
real install keeps projects in ~/.gexocreator/projects and nothing is lost on reboot. The row still
had no business showing a path: it now reads "Kept with this project: <file name>" with Play and Open
folder as the actions.

On the wide layout the page had three content widths: the stand-in notice ran to the full width, the
caption field stopped short, and the platform rows put the name at x 40 and the buttons near the far
edge, so a row's label and its own buttons were most of a screen apart. The whole publish body now
sits in one column with a 760px ceiling: notice, caption, time field and rows share one right edge,
and a row's buttons sit with its name. Measured on the 1440 frame: notice ends at x 782, caption box
ends at 782, and the row buttons end inside the same column at 713.

The status line repeated the button's own label ("Export pack" beside an Export pack button). It
states the state now: "Linked" or "Not linked" for the platforms that take an account, "Manual only"
for the export-only ones.

Tests: the schedule control is a labelled button now, so four test_ui lookups moved from
by_tooltip("Schedule") to button(page, "Schedule"). test_ui + test_publish + test_widths 110 passed,
browser publish screens 2 passed.

## 2026-12-06 - the poster frame plays, and the hash leaves the screen

The video row was printing the file's name, which is a content hash (af1764f2.mp4). A hash is an
internal identity and does not belong on the screen: the row now reads "Saved in this project", and
the project title is already the heading above the thumbnail, so it is not repeated there either.

The poster frame is now the play control, which is what a picture of a video means everywhere else.
Tapping it calls the same opener the Play button uses, and the image carries the label "Play the
video" for a screen reader. The Play button stays because it is the keyboard-focusable affordance.

Proven the tap is wired, not just drawn: after a click at the centre of the picture, the app's log
holds seven xdg-open lines. That is also the next defect, in the web build: open_target runs the
opener on the machine serving the app, so a headless host fails every browser attempt and the user
sees nothing at all, with no message. Playing the video in the browser needs a route that serves the
file; that is a chunk of its own, not a tweak.

The stand-in notice is untouched, deliberately: it is what makes demo mode honest.

Tests: test_ui + test_publish + test_widths 110 passed; browser publish screens 2 passed, with the
cover-image test now looking for the play label it is given.

## 2026-12-06 - the badge, the visible failure, and the player we are not building yet

A wired picture with no mark on it is an affordance nobody finds, so the poster now carries a play
badge in its bottom-right corner. The badge is inside the same tap target, so pressing it plays too.

The opener now checks xdg-open's exit code instead of spawning a process and forgetting it. When
nothing can open the file, the app says so in a dialog: what happened, and the path as selectable
text so it can be copied and opened by hand. That is true on a desktop and in a browser, which is
the half of the problem that cannot be wrong. Before this, the only record of the failure was a line
on the server's stderr and the person at the screen saw the same picture as before.

Known limitation, on the record: in the web build the opener runs on the machine serving the app, so
playing the video in the browser cannot work. A route that serves the file to the page is work for
the day packaging comes up, which is deferred, and it is not being built now. The dialog above is
what the user gets until then.

Tests: three test_ui fakes for the opener had to learn that it now calls subprocess.run and checks
the exit code; they filter to xdg-open so a cover render's ffmpeg call does not look like one.
test_ui + test_publish + test_widths + test_errors 113 passed; browser publish screens 2 passed.

## 2026-12-06 - every line of text at two widths, and the canvas fact the check rests on

- Why pixels. Flet paints text on a canvas: every semantics node in this app has **zero** DOM text nodes
  (measured on "Play the video", "Projects", "New project", "Publish", "Settings": 0 text nodes and 0
  Range rects each), the string lives in aria-label or in textContent, so a Range over a node spans
  nothing and `getClientRects` returns nothing. UI text can only be checked by measuring ink.
- What a text node is here: a **leaf** semantics node. A container has text-carrying children and its
  textContent is their labels joined with no separator. Measured on Settings at 1440: the body node has
  no aria-label, its textContent reads 'SaveTest key' (two buttons), its box is 1392x705 and it holds 8
  ink bands whose last is a single run, so the line rules alone call that a one-word last line. The leaf
  test is what excludes it. The empty-idea warning is the other shape and is real text: 268x17 at 360,
  no aria-label, its text in textContent.
- The sweep (`tests/browser/test_line_breaks.py`): Projects, Publish, New project, the empty-idea
  warning (pressed, then measured), Settings, at 360x800 and 1440x900. 57 text nodes measured at 360 and
  62 at 1440; no line ends on a single word. The sweep asserts the warning string is on the screen, so it
  cannot pass by measuring nothing.
- Pinned by fixtures, not by a threshold: the two strings that really broke (the idea warning, the
  "Could not open it here" dialog title) must be caught, and five boxes must not be flagged, including
  the two that made the first version cry wolf on every screen and the Settings container above.
- Re-broken on purpose: the warning lengthened, the 360 sweep failed with
  `360px New project, empty idea: 'Type your idea first, e.g. 3 tips for saving' ends its last line on
  one word`, then reverted.

## 2026-12-06 - what a call costs: the meter, and the numbers it read

- The pipeline discarded `usageMetadata`, so a live run had no record of what it spent. `GeminiBackend`
  now keeps `last_usage`: the model that answered, plus every field of that response's usageMetadata.
- Proved with one script call and one short TTS line (`tools/live_usage_check.py`; the wrapper's trap
  deleted the key file and it was checked gone afterwards):
  - script, `gemini-3.8-flash`: prompt 107, candidates 388, thoughts 871, total 1366 tokens.
  - voice, `gemini-3.1-flash-tts-preview`: 24 characters of Arabic -> prompt 9, audio 80, total 89
    tokens, 2.70 s of audio.
- Neither response carries a price. Cost is those counts times the published rate for the named models;
  the meter measures the counts, not the money.
- The seed name `gemini-3.8-flash-tts` is listed by `models.list` but did not answer generateContent, so
  the voice came from `gemini-3.1-flash-tts-preview`. The 4-line real-voice run did not print its model.
- Scene count: asked for 2, the script came back with 2. The prompt asks for n; `fit_scene_count` holds
  it, because a real call returned 3 scenes for a 2-scene form.

## 2026-12-06 - why the voice came from 3.1, and what a second of billed audio is

- `gemini-3.8-flash-tts` does support `generateContent` (models.list says so, and the call reached it). It
  answered HTTP 429: quota `generate_content_free_tier_requests`, limit 10, model gemini-3.8-flash-tts,
  "requests per day limit exceeded on Free Tier", retry in about 26 minutes. So this key is on the **free
  tier** for that model, the daily cap was spent, and the retry list moved on to
  `gemini-3.1-flash-tts-preview`. Nothing was billed for any of these calls.
- The audio token rate is exactly the published 25 per second, measured on the audio as the API returns
  it: 81 audio tokens for 3.24 s = 25.0/s. The same audio is 2.80 s after our own `trim_silence`, which
  is 28.9 tokens per trimmed second. There is no fixed overhead per line; the apparent 29.6/s earlier was
  trimmed seconds used as the denominator.
- **Silence is billed.** The tokens are charged on the audio the API returns, before our trim, so
  tightening `trim_silence` saves timeline and no money. The natural assumption is the opposite, and
  someone will optimise the trim and expect the bill to move.
- Probe: `tools/tts_probe.py` (key deleted by its wrapper's trap, checked gone).

## 2026-12-06 - one video, one voice: the model is pinned per project

- The free tier allows 10 requests a day on `gemini-3.8-flash-tts`; line eleven used to fall back to
  `gemini-3.1-flash-tts-preview`, so one video could be narrated by two models with nothing on screen
  saying so.
- `Project.voice_model` is decided once, when the project is first voiced, and saved with it.
  `GeminiBackend.pin_voice` makes a pinned voice one call, not a walk down the fallback list; a 429
  raises `QuotaError` carrying the API's own retry wait. `Scene.voice_model` records the model that
  actually voiced each line.
- Proven offline: a stubbed 429 on the pinned model raises with `retry_after` and never tries the other
  model (`tests/test_gemini.py::test_a_pinned_voice_never_falls_back_to_another_model`). No live call was
  made for this, so the real quota path is proven against a stub, not against the API.
- The stop reaches the user as a sentence, through the existing error mapping: "Gemini is rate limiting
  this key. It asks for a 1550 second wait, then press Retry - the scenes already voiced are kept."
- The voice cache is keyed by the model tag, so switching a project's model re-voices every line instead
  of mixing: the rule cannot be broken by the cache.
- Not built: the screen that offers the choice between waiting out the quota and switching the whole
  project to the other model. Retry is the only path the app offers today.

## 2026-12-06 - every file is named from its title, and the id stays the internal key

- One module builds every name (`gexocreator/core/naming.py`): the project json, the video, an aspect
  variant, the scene wavs, the poster and the export pack all share one stem, so a surface that shows a
  file and the code that writes it cannot drift apart.
- The stem is the title, kept in whatever script it is written in: "ثلاث نصائح للنوم العميق" becomes
  `ثلاث-نصائح-للنوم-العميق`, and `5 tips: better sleep?` becomes `5-tips-better-sleep`. The id appears
  only when another project already holds that title (`Sleep-tips-bbbb2222`), which keeps two projects
  called "Sleep tips" from overwriting each other without putting a hash on every file.
- The id is still the key: it is what the JSON carries, what a copy compares, and what the host re-render
  keeps, so one re-rendered project does not become two rows.
- Files written before this change carry the id instead of the title. Saving removes the other file with
  the same id, the projects list shows a project once even if it is on disk twice, and deleting a project
  takes the id-named files too, or the list keeps a row for a project that is gone.
- Checked on pixels: the publish screen at 1440 with an Arabic title, `docs/frames/publish_name_from_title_1440.png`.
  It reads the title, shows the poster, the caption and the platform rows, and carries no hash anywhere.
- Tests: 86 in `tests/test_ui.py`, 30 in `tests/test_pipeline.py`, 35 in publish/scheduler/host, 4 in
  `tests/test_naming.py`. The UI tests that cached a project's file stem now re-read the folder, because a
  title edit renames the file.

## 2026-12-06 - the wait-or-switch card, read on pixels against a stub 429

- Why it exists: the free tier allows ten requests a day on the newest voice. A twelve-line project that
  hits the cap used to be told to wait, with no mention that the other model exists - and the switch it
  would have taken silently produced two narrators in one video.
- The card now says three things: which voice the switch would use, what it costs (one request per line,
  so the number is every line re-recorded), and what that model's cap is. The cap is the number the model's
  own 429 carried - `QuotaError.limit` / `.model`, remembered per model in settings - and when that model
  has never refused the line says its cap is not published rather than guessing at one.
- The wait is a clock time in the user's own zone, not a countdown: midnight Pacific converted to the
  machine's timezone (`errors.reset_local`), with the day named when it is not today.
- Checked on pixels at 360x800 and 1440x900 against a stub that answers every voice call with the 429 a real
  key produced: `docs/frames/quota_switch_360.png`, `docs/frames/quota_switch_1440.png`. Both read the
  quota sentence, the model name, "Switch: 12 requests, every line.", the cap line, and the Retry /
  Switch voice model / Settings row.
- Two label defects were caught by looking: "Switch to gemini-3.1-flash-tts-preview" wrapped at 360 and left
  "preview" alone on its last line (now "Switch voice model", with the model named on its own line above,
  and a test asserts the button is one line tall at 360), and the cost sentence wrapped so its last line was
  the single word "wall." (now short lines that each fit one line).
- Not covered by the line-break sweep: that sweep walks Projects, Publish, New project and Settings on a
  seeded project; this card only appears after a quota failure, so its strings were checked by eye on the
  two frames above, not by the pixel detector.
- Proven offline against a stub, not against a live quota: the app has never hit a real 429 with this card
  on screen.

## 2026-12-06 - the quota card's lead-in, the publish fold, and label contrast read off the pixels

- **The model id gets a lead-in.** A bare `gemini-3.1-flash-tts-preview` only means something to someone who
  already knows what it is. The card now reads "Would switch to" on its own line, then the id, then the cost.
  Two lines rather than one because "Would switch to <id>" does not fit a 360px card and would leave the id
  alone on the last line - the defect this project keeps finding. Frame: `docs/frames/quota_switch_lead_360.png`.
- **The last platform row is not cut by the nav.** Measured at 1440x900 after scrolling to the end: the
  Snapchat row ends at y786 and the fixed nav starts at y820, so it clears. The screen scrolls; the earlier
  frame was the top of a long page. Pinned by `tests/browser/test_publish_fold.py::test_the_last_platform_row_clears_the_bottom_nav`.
  Frame: `docs/frames/publish_bottom_clear_1440.png`.
- **Label contrast, from the rendered pixels.** Every text node on the publish screen was sampled at five
  scroll positions and two widths: the background is the most common colour in the node's own box and the ink
  is the pixel furthest from it, with the page background excluded and a 4px inset so a filled button's rounded
  corner is not read as ink. Lowest figures: "Manual only" 5.57, "Not linked" and "Set a time, then press
  Schedule below." 5.64, "Export pack" 5.89, row actions 7.10-7.22, body text 15.15. **Nothing below 4.5:1**,
  so the dim impression is not a contrast failure at either width.
- Two labels could not be measured this way: "Post caption" and "Publish at" are TextField floating labels and
  this build exposes no semantics node for them (the same limitation the first-run test records for the idea
  box). They are visible in the frames; they are not in the numbers.
- A row on a wide screen merges its status text into one container label ("Telegram channel / Not linked"), so
  "Not linked" is measurable at 360 and not at 1440. The test prints that rather than failing on it.
- **The publish screen is localised.** With `ui_lang: ar` the whole screen reads Arabic: محفوظ في هذا المشروع,
  فتح المجلد, تشغيل, نص المنشور, حفظ, تعديل المشاهد, حدّد الوقت ثم اضغط جدولة بالأسفل., وقت النشر, ربط الحساب,
  جدولة, حزمة التصدير, غير مربوط, and the nav. The English frame was an English UI language, not missing
  strings. Platform names stay Latin because they are brand names. Frame: `docs/frames/publish_ar_1440.png`.
- The content column is `fit(760)` and aligned to the reading edge, so at 1440 about half the window is empty in
  both languages. Unchanged, and worth a decision rather than a silent fix.

## How to repeat
- Offline: `python -m gexocreator "idea" --demo --scenes 3 --out /tmp/out`
- Tests, in three parts (about 100 s, 94 s and 52 s on one core; the whole suite takes about 250 s):
  - `python -m pytest tests/test_caption_bounds.py tests/test_cover.py tests/test_errors.py tests/test_frame_geometry.py tests/test_gemini.py tests/test_hook.py tests/test_host.py tests/test_wrap.py -q`
  - `python -m pytest tests/test_live_client.py tests/test_music.py tests/test_publish.py tests/test_rtl_mixed.py tests/test_scheduler.py tests/test_timing.py tests/test_ui.py tests/test_widths.py -q`
  - `python -m pytest tests/test_pipeline.py -q`
- Browser suite: `python -m pytest tests/browser -q` (about 115 s, split with `-k "not no_key_card and not no_label_overflows"` and `-k "no_key_card or no_label_overflows"`)
- Web UI: `python -m gexocreator.ui --web`

## 2026-12-06 - why the script came from a model nobody picked

- The open question: a run's script came from `gemini-3.6-flash` while the setting asked for
  `gemini-3.8-flash`, and no reason was captured anywhere - not on screen, not in the project file, not
  in any log. The app writes no log file at all, so the question was unanswerable after the fact.
- The cause is structural, not a mystery about 3.8: `_first_ok` walks the fallback list, and on any
  error whose text matches `RETRYABLE` (404, 400, 429, 500/502/503/504, timeouts, network) it cooled
  that model for five minutes and moved to the next. The error object was kept only as `last`, then
  dropped on the floor when a later model answered. So "which model answered" was recorded and "why the
  others did not" was not.
- `_first_ok(..., attempts=None)` now appends `{"model", "reason"}` for every model that refused, and
  the reason travels on the raised error as `e.attempts` when every model refuses. `script()` and `tts()`
  put the list into `last_usage["attempts"]`, beside the model that answered.
- Proved offline, no live call: a stubbed 404 on `gemini-3.8-flash` falls through to `gemini-3.6-flash`,
  `last_usage["model"]` names 3.6, and `last_usage["attempts"]` carries the 404 text
  (`tests/test_gemini.py`). A second test drives `_first_ok` with two refusing models over two rounds
  and asserts all four reasons are kept and carried on the error.
- The money side is narrower than it looked: the meter already prices the model that answered
  (`last_usage["model"]`), so a fallback run's token record names 3.6 and is not billed as 3.8. There is
  no cost estimate in the app today - the meter measures counts after a call, not a forecast before one.
- Not proven: whether `gemini-3.8-flash` answers a text call today. The one live script call on record
  (the meter probe above) did answer from 3.8, so a refusal would be intermittent (quota, a region, a
  retired name). Answering it needs a live call, which needs the owner's go-ahead.
- Not built: anything on screen that says a fallback happened. The reason is now recorded, so the screen
  has something to show; showing it is the next step.

## 2026-12-06 - what the script call's thinking costs, measured

- The script prompt as the app builds it (`build_script_prompt`, 355 characters), sent to
  `gemini-3.8-flash` with `responseMimeType: application/json` and no thinking setting, which is what
  the app sends today:
  - HTTP 200, `finishReason: STOP`, `modelVersion: gemini-3.8-flash`.
  - usageMetadata: prompt 106, candidates 367, thoughts 765, total 1238.
  - At the published paid rates ($0.75 per 1M input, $3.75 per 1M output including thinking, through
    31 Dec 2026 - https://ai.google.dev/gemini-api/docs/pricing, fetched today): $0.00432, of which
    $0.00008 is input and $0.00425 is output. **Two thirds of the output bill is thinking**, not text.
  - The script parsed: 3 scenes, narration 26/31/30 words, 3 bullets each.
- The reduced-thinking call did not return. `thinkingConfig: {"thinkingLevel": "low"}` - the parameter
  the thinking doc names as supported on 3.8 Flash, where `minimal` is documented as an error and
  `medium` is the default - timed out at 40 s, and a second attempt timed out at 90 s. No 503, no 429,
  no error body: the request simply never answered. So there is no reduced-thinking number to compare,
  and the default path is unchanged.
- The key is on the free tier, so neither call was charged. Key file deleted as the first step after
  reading it, in the same command, and the vault directory checked empty afterwards.
- Not proven: whether `low` would cut the bill if it returned, and whether the hang is the parameter or
  the model's queue at that moment. Nothing in the app was changed for this.

## 2026-12-06 - the fallback notice, and the two things the frame test found

- The notice is built from `errors.fallback_notice(model, reason, next_model, lang)`: two lines, the
  reason in the user's language and the two model ids alone on the second line.
- It was first written into the run's status line. The frame test could not find it: the very next
  progress tick rewrote that line, so the notice was on screen for milliseconds. It now has its own
  Text under the progress bar, and stays there for the rest of the run.
- It was first one Text with a newline between the lines. On screen that is one bidi paragraph, and the
  ids were laid out as part of the Arabic sentence above them: the semantics node for the notice carried
  Arabic and latin in one string, which is exactly the shape that reorders. It is now two Texts, each
  its own paragraph, and the test asserts on the rendered leaf node that the ids line carries no Arabic
  letter.
- `tests/browser/test_fallback_notice.py` boots the real app against a stub Gemini on 127.0.0.1 that
  answers 503 for the first model and a script for the second, then reads the semantics nodes and keeps
  the frame. Both widths pass: 360 and 1440, ids inside the viewport at both, `gemini-3.8-flash →
  gemini-3.6-flash` reading left to right in the picture (`/downloads/fallback_notice_360.png`,
  `/downloads/fallback_notice_1440.png`).
- Not proven: the notice has not been seen on his own machine, and the 1440 layout puts the form in the
  right-hand column with the notice right-aligned inside it, which is correct for RTL but was not
  compared against a design.

## 2026-12-06 - the confirmation bar and the scroll position

- Measured on the real app at 1440, scrolled to the end with real wheel events: showing a snackbar moves the
  list by 50px and it does not come back. The offset goes 664 -> 614, and 664 is the end of the list.
- It is the bar, not the action that raised it: pressing Schedule with an empty time field shows only
  "Invalid time" and changes nothing else, and the content still moves 50px.
- Not a harness artefact. The first runs reached the bottom with the test helper that pokes the DOM
  `scrollTop`, which could plausibly have been the thing snapping back; six real wheel events give the
  identical 50px.
- The bar is innocent, and the A/B that says so is three runs with one variable at 1440 with the list at
  its bottom: `snack()` drawing nothing at all leaves the offset at 664; `snack()` doing one bare
  `page.update()` and drawing nothing leaves it at 614; the overlay bar drawn and flushed leaves it at 614.
  So the 50px is a property of flushing the page, not of the bar, the dialog or the overlay.
- It only bites at maximum extent. With the same flush, the offset is 616 before and 616 after at mid-list,
  where 664 is still reachable. So the defect is the bottom of a long list, not every render everywhere.
- The move is real in pixels, not only in the DOM: cross-correlating the frame before the press against the
  frame after the bar had gone, over rows 90..770, aligns best at +50 (mean absolute difference 1.5 at +50
  against 10.1 at zero), so the content sits 50px lower and stays there.
- During the flush the semantics scroller is destroyed and rebuilt: for about 0.2s no overflowing scroller
  exists at all, and it comes back at 614 with `clientHeight` 705 and `scrollHeight` 1369 unchanged on both
  sides. 664 is still reachable, so what Flutter clamps is its own scroll position during the relayout, and
  it does not restore it.
- A persistent host does not avoid it either. Mounting one container in `page.overlay` at startup and
  flushing only that container (`host.update()`, no `page.update()`) still goes 664 -> 614 at the bottom,
  while mid-list stays at 616. Two things were learned from it: the clamp is not caused by the page-wide
  flush specifically, and a control-level update from the timer that hides the bar does not reach the client
  at all - the bar stayed on the screen - so that path is not usable as it stands.
- A trap in that host pattern, worth a line because it is otherwise the obvious way to do this: the timer that
  hides the bar sets `visible = False` and calls `host.update()`, and the bar stayed on the screen in both
  positions. A control-level update issued from that background thread does not reach the client, so anything
  built on a mount-once host has to flush from the UI thread or not at all.
- The list is not a lazy builder: the publish view is a `Column` with `scroll=ft.ScrollMode.AUTO`, which is a
  single scroll view over a built column, so Flutter has no estimate of the maximum to get wrong and there is
  no `itemExtent` to set. That rules out the estimated-extent explanation for this page as it stands; the
  remaining candidates are a viewport that changes for one frame during the relayout, and the position being
  clamped by Flutter's own relayout bookkeeping.
- So the fix is not the bar and not the flush granularity. The remaining measured options are to stop the
  clamp from happening (something that keeps the extent exact during a relayout) or to save the offset
  around a flush and restore it, which is a workaround and would be named as one.

- **A clamp, not a lost extent** - and the first attempt to prove otherwise was wrong. Wheeling to the bottom
  again after the bar had gone read 614, which looked like the page's extent being 50px shorter for good. It
  was not: those wheel events were sent with the pointer parked at (3,3) by `shot()`, which parks it before
  every frame so a tooltip cannot sit over a row, and a wheel from the corner goes nowhere. With the pointer
  moved back onto the list the bottom is 664 before the bar, 664 after it, and 664 after a tab round trip. So
  the extent comes back and the offset is what stays clamped. The user-visible cost is the smaller one: the
  content jumps 50px when a confirmation appears at the bottom of the list, and stays jumped until they scroll.
- Any future wheel measurement in these tests has to move the pointer back onto the target first. An
  instrument that changes the state it measures is worse than no instrument, and this one cost a wrong
  severity report.
- The bar's own footprint, measured from a two-frame difference at two thresholds: the solid bar is rows
  772..819 (48) and 772..825 with its soft edge (54), its bottom landing exactly on the navigation bar's top at
  820. Neither figure is the 50px the extent loses while it is up, so the missing 2px is a gap, a divider or
  rounding in the layout rather than the bar's paint. Taking the bar out of layout makes the question moot.
- While the bar is up the page reports no overflowing scroller at all, so `clientHeight` and `scrollHeight` do
  not merely fail to show this defect - they stop describing the thing being measured.
- **Fixed as a workaround, not as the design.** `snack()` remembers whether the publish list is at its end
  and, after the flush, puts it back there. The two honest causes were tried first and both were eliminated
  by measurement: an exact extent (`itemExtent`) is not available because the list is a `Column` with
  `scroll=AUTO`, which builds every child, and a stable key on the scrolling Column was added and the offset
  still went 664 -> 614. What was left is a workaround, and it is labelled one here and in the commit.
- Why the target is the end of the list rather than the remembered number: the extent is intact, so the end
  is the honest target and cannot drift, and the clamp was only ever measured at the end (mid-list 616 stays
  616). A restore that wrote an offset back over a list the user was part-way down would be worse than the
  jump it fixes, so it never runs unless the list was at its end.
- Two traps found while building it, both of which cost a run each. `scroll_to` is a coroutine in Flet 1.1.4:
  calling it without awaiting returns a coroutine that never runs and raises nothing, which reads on the
  screen as "the API does not work" rather than "the call never happened". And the clamp arrives as a
  `ScrollType.USER` notification, so a guard built on "the user moved it" has to distrust exactly the event
  the clamp sends; the restore therefore uses the list's own position and a quiet period rather than the
  event type. Real wheel scrolling in this app reports `START`, `UPDATE` and `END` and never `USER`, so the
  type was tried and cannot carry the guard - which is why the guard is not built on it.
- The general form of the coroutine trap, because it will happen again in this stack: a call that raises
  nothing and changes nothing on the screen is a missing `await` before it is anything else. `scroll_to`,
  `page.run_task` and every other `async def` on a Flet control behave this way.
- The confirmation is a dialog, and while it is up the page takes no wheel at all: four wheel events with the
  pointer on the list leave the offset at 664. So the second restore cannot overwrite a scroll the user made
  while the bar was up - the case does not arise - and the check that the list is still at its end before
  restoring is there for the day the platform stops being modal, not because it was ever exercised.
- The bar closing is a second flush, and it clamps again: restoring once when the message appears puts the
  list back at 664, and it is at 614 again once the bar has gone. `SnackBar.on_dismiss` is the hook for the
  second one. Measured with both: 664 before the bar, 664 while it is up, 664 after it has gone.
- The guard on the fix, measured: scrolled to a fraction of the list, pressing Schedule leaves the offset at
  616 -> 614, which is Flutter rounding the same position, and it does not send the list to its end. The
  width tests are unchanged by any of this: 560 centred at 1440 (x=440..999), window minus 24 at 360
  (x=12..347), both clear of the navigation bar.

- **The bar is painted in the overlay, not shown as a dialog.** Measured with it up at 1440: a canvas tap
  at the Settings tab navigates, and six wheel events move the list from 664 to 0. So nothing outside the
  bar's own rectangle is blocked, and the bar itself absorbs a tap (`on_click`) so a press on it does not
  reach whatever it covers.
- What the dialog version did is recorded as unproven, not as a finding: a semantics click on Settings did
  not navigate while it was up, but semantics clicks and scroll-offset reads are exactly the instruments that
  turned out to be unreliable during a flush, so "the dialog froze the page" was never measured on the canvas
  and is not claimed here.
- The restore now re-checks its conditions at the moment it runs, not when the flush happened. With the bar
  non-modal the user has a second of their own between the two, and a first version pulled a user who had
  scrolled to 0 back to 664 when the bar went. Measured after the fix: scrolled to 0 under the bar, left at
  0. The two conditions are that the list is still at its end and that it has not moved for SCROLL_GUARD_MS.
- The width helper `_nav_top` had to stop assuming the navigation bar is dark: it reads 32 against a body of
  18, and a "darker than 25" rule walked past it and returned the body's edge instead - which passed before
  only because the dialog dimmed the page. It now takes the bottom row as the reference and returns the
  first row that differs from it. Measured: 560 wide and centred at 1440 (x=440..999, bottom 819, nav top
  820) and window minus 24 at 360 (x=12..347, bottom 719, nav top 720).

- **Instrument rule, learned the hard way twice.** The scroll position is only readable while the scroller
  exists, and it does not: after any flush the semantics scroller is absent from the DOM for about 0.2-0.4s.
  So a read taken during or just after a flush returns `None` or a stale number, and two conclusions were
  built on exactly that - "the bar freezes the page" and "the wheel does nothing under the bar" - before the
  positive control (same wheel, same pointer, no bar: 664 -> 0) showed the instrument was fine and the reads
  were not. Any measurement of the scroll position must poll for the scroller to come back, with a bound, and
  fail loudly if it never does. A single read that returns `None` is not a measurement.
- And pick a click target whose effect is unmistakable in a frame: a tab that is already showing looks
  identical whether the click landed or not, which is how one attempt measured nothing and looked like a
  frozen page.

## 2026-12-07 - the Publish tab told a user with projects that he had none

- Measured at 360 with one seeded project on the Projects tab: opening Publish showed "No projects yet", a
  flat contradiction of the list one tab to the left. Both the Publish and Edit views returned that string
  whenever no project was open, which is a different state from having none.
- Fixed with a `pick_project` line ("Open a project first" / "افتح مشروعا أولا") chosen by `list_projects()`:
  nothing on disk still says "No projects yet", which is the true line there.
- Proved both ways in the browser: with a seed, Publish says "Open a project first" and not "No projects
  yet" (`/downloads/publish_no_project_360.png`); with nothing on disk it still says "No projects yet". The
  first test was run against the old build and failed with the exact contradiction in its message.
- i18n parity holds: 157 keys in both languages, no key in one and not the other.

- Navigating to another tab and back resets the offset to 0. Expected for a tab change; a scroll offset that
  survived a tab round trip is a defensible expectation too, and it was considered and left alone.

- The new line had only ever been rendered in English. The Arabic half is a different string in a different
  direction, so it got its own test at 360: `test_the_arabic_publish_tab_asks_for_a_project_too` opens النشر
  with a seed on disk and reads "افتح مشروعا أولا" right-aligned under the title, on one line, nav showing
  النشر selected, and not the empty-library line (`/downloads/publish_no_project_360_ar.png`). Seen by eye in
  that frame, not only asserted.
- `tests/browser/test_screens.py` is 181 s as a whole file, longer than one 120 s command window. A
  truncated run of it is a partial pass and is reported as one; a complete pass needs the file detached
  (`setsid`) and polled, which is how the 11-test pass above was obtained (11 passed in 180.94 s).

- **The decision, so the next empty state follows it:** an empty state is one line, centred in the reading
  column, in the middle of the page - never a line pinned under the title. The Projects tab already did
  this; the Publish and Edit tabs pinned theirs, and an empty page that centres its line in one view and
  pins it in another reads as unfinished even when nobody can say why. `no_project_open()` now returns the
  same construct `projects_view` uses instead of a bare `ft.Text`, so the two states match by construction
  and not by coincidence.
- Measured at 360 and 1440, English and Arabic (four parametrised cases): the line's own box is inside the
  viewport, inside the 760 column at 1440 (340..1100), its centre within 24px of the middle between the
  title's bottom and the navigation bar's top, and its top at least 100px below the title. That last one is
  the assertion that fails when the line is pinned; without it the check passes on the old build, because
  the old build's smallest node carrying the line's name is the page container itself (312x604 at y=82), and
  a container's centre is the page's centre. Run against the old build, the tightened test fails on both
  360 cases. Frames: `publish_no_project_{en,ar}{360,1440}.png`.
- Seen by eye, not only asserted: at 1440 the line sits at y~404 in the page middle, inside the column at
  its left edge, exactly where the Projects empty state puts its own; at 360 in Arabic it is right-aligned
  at the column's right edge in the page middle. Neither is clipped.

### The key is part of the claim

A stored green says "this tree passed". If the record is filed under anything else - a commit hash, a timestamp, a run id - then it is a claim about something it was not measured against, and the two ways it fails are both silent: it stands for code that changed, or it is thrown away for code that did not. This file has claimed since 2026-12-07 that browser greens are keyed to the tree, and `tools/units.py` filed them under the short commit hash, so a docs-only commit discarded every measured browser shard and re-bought 105 s and a Chrome boot per file - measured on the real gate: b135b44 to dca9878 (`docs/VERIFICATION.md` only, tree identical) restarted shard 1/18. Fixed by filing under the tree key. When you add a cache, write down what it is a claim about, and make the key that thing; a key you did not choose deliberately is a claim you did not make.

What the key is made of, as a list rather than a phrase. The key is `sha1` over the sorted pairs of path and
file content for every path `git ls-files` reports, minus four exclusions: `docs/`, root-level `*.md`,
`.units-state.json`, `.browser-state.json`. Everything else that is tracked counts - the app, the tests, the
configs, `.gitignore` itself. Untracked files count for nothing, so a new file nobody staged cannot move the
key. A tracked cache artefact does count: `__pycache__/*.pyc` is not on the exclusion list, so a repo that
commits one has a key that moves when a test is merely imported, and the fix is a `.gitignore`, not a longer
list here. `python tools/units.py key` prints every path that went into the hash, with its digest, and every
tracked path that was left out, then the key itself; the definition is that output, not this paragraph. It
exists because "a hash of the tree's contents" read as true for a day while the shard results were filed
under the commit hash, and a phrase that enumerates nothing cannot be checked against the code.

Why the key covers the harness as well as the app. A shard's number is produced by `tools/units.py`,
`tests/conftest.py` and `tests/browser/harness.py` as much as by the app: a measurement taken by a different
harness is not comparable to one taken by this one, and the split and coverage rules themselves change what a
green means. So a key that excluded `tools/` or the harness would let a change in how a thing is measured keep
the old measurement alive, which is the same silent failure the key exists to prevent, only harder to see -
the app would be unchanged and the green would be about a runner that no longer exists. The cost is real and
was paid three times on 2026-12-10: every runner fix moved the tree key and threw away 33 measured browser
files, about thirty minutes of windows each time. That is the price of the key being whole-tree, and it is
cheaper than a green nobody can date.

**If the key is ever split, the measurement code goes in the part that invalidates, not the part that
persists.** A cheap-app key that survives a harness change is a stored green about a runner that has been
edited, and nothing downstream can tell.

What that cost on 2026-12-10, recorded because it is the number the next decision needs. Eight commits went in
that day - six to the runner, one docs, one test-only - and every one of the runner and test commits moved the
tree key. Each move threw away both gates: units re-measured its 38 files and re-ran six shards (about five
minutes of windows, paid five times), and the browser gate re-measured its 33 files before it could size a
shard (about forty minutes of windows, paid four times). That is roughly three hours of the day spent measuring
the same files because the thing being changed was the thing that measures them.

The shape that would fix it is a key in two named parts: app inputs and harness inputs, so a test change re-keys
the unit records and not the browser measurements, and the browser gate can say "measured by harness X" the way
it says "measured on tree Y". It is not done here because it changes what every stored green means and needs its
own full re-measure - a scheduled decision with a cost attached, not a line to slip in between shards.

## 2026-12-07 - the unreadable-project row, rendered for the first time

- The row that says a project file would not load had never been on a screen. It is the only way out of a
  damaged save, because the project it belongs to cannot be opened, so it got a browser test: a damaged file
  beside a good one, at 360 in Arabic and at 1440 in English (`/downloads/broken_project_ar360.png`,
  `/downloads/broken_project_en1440.png`). The row was there, inside the viewport and inside the reading
  column, and its delete button was reachable.
- What the frame showed that the assertion did not: the app names project files from their titles, so a long
  title is a long file name, and a 52-character name at 360 wrapped across three lines and turned the row
  into a paragraph. The name is now shortened in the middle (`name[:18] + "…" + name[-11:]`), which keeps the
  start and the end - enough to know which file is about to be deleted - and the row is at most one line
  taller than the same row with a short name.
- Two honest limits on that test. The height comparison is a guard, not the defect check: it passes on the
  old build too. The assertion that fails on the old build is the one that the long name is shortened, and
  both widths fail it there. And the shortening is a display decision, not a data one: the file on disk is
  untouched, and deleting the row deletes the whole file.

## 2026-12-07 - the could-not-open dialog, and the path that accessibility cannot see

- When nothing on the machine can open a project's file, the app shows a dialog with the file's path and a
  Close button, because the alternative is silence: a tap that does nothing and a file the user cannot reach.
  That dialog had never been rendered. It is now: `/downloads/open_failed_ar360.png` and
  `/downloads/open_failed_en1440.png`, taken by tapping More -> Open folder on a seeded project, where
  `xdg-open` fails the way it does on a machine with no viewer.
- At 360 the path wraps inside the dialog on three lines and stays inside it; at 1440 it is one line. The
  dialog's own Close button dismisses it, which the test checks.
- ~~**Found while writing that check, not fixed:** the path is a selectable `Text` and it does not appear in
  the semantics tree at all.~~ FIXED in 9815cc3 (recorded 2026-12-07, re-checked 2026-12-14): the path is
  ordinary `ft.Text` and the copy is a labelled button, so it is announced and a test can read it. The
  sentence that followed it The dialog's title, help line and button are all there and the path is not, so
  the one thing the dialog exists to hand over is invisible to accessibility tooling, and a test cannot read
  it. The path is therefore checked by eye in the frames above, and the machine check covers only the dialog
  and its dismissal. Whether to trade selectability for a readable node is a decision, not a bug fix.

## 2026-12-07 - the path in the could-not-open dialog, and a guard for strings nobody has looked at

- `ft.Semantics(label=...)` around the selectable path did not surface in the semantics tree, with or
  without `container=True` (tried both, on this Flutter version, in the real dialog). So the trade the parent
  did not want was avoided another way: the path is ordinary `Text` - in the tree, readable, announced - and
  the copy is a labelled button beside it. One tap beats dragging a selection across a path on a 360 screen.
- Two Flet traps met in one handler. `Clipboard.set` is a **coroutine** in this version, so calling it does
  nothing at all - the same trap as `scroll_to`. And a snackbar raised from inside a modal dialog sits behind
  it, so the confirmation ("Path copied" / "تم نسخ المسار") is drawn in the dialog, next to the button. The
  test taps the button and looks for that line, so a button that looks right and copies nothing fails.
- The dialog's own sentence said "select it to copy" when the path had stopped being selectable; the copy in
  both languages now says "copy it and open it yourself".
- **New guard:** `tests/test_i18n_coverage.py` reads the keys the app can reach (`L("...")` in app.py,
  including the ones built by concatenation), takes each English string, and fails if no file under `tests/`
  mentions it. Twenty-eight strings were in that state; each is now either asserted or on the allowlist with
  its reason - fourteen are option labels on screens the suite walks, nine need a render host, a live model
  call or a seeded state the suite never builds, and five are sentences beside a control that is itself
  asserted. The allowlist in the code is the count of record. The comparison
  is exact equality, so when an allowlisted string does get covered the test fails and the entry is pruned.

## 2026-12-07 - the silent class: every Flet call that is a coroutine in this version

- Two of these had already been found the hard way (`scroll_to`, `Clipboard.set`). This is the sweep for the
  rest. The app was scanned for calls into every Flet method that is a coroutine in 1.1.4, and each site was
  read for a wrapper:
  - `page.pop_dialog`, `page.show_dialog`, `page.update`, `page.run_task` - the only four `page.*` methods the
    app calls, and all four are **sync** in this version (checked against `ft.Page`, not assumed).
  - `col.scroll_to` (the scroll restore) - awaited inside its own task. Correct.
  - `form.scroll_to` (the new-project form) and `idea.focus` - both through `page.run_task`. Correct.
  - `clip.set` (the copy button) - `page.run_task`, fixed earlier tonight. Correct.
  - **`page.launch_url` handed to `open_path` as a plain callable - wrong, and fixed here.** It is a coroutine,
    so on Android/iOS the call returned a coroutine nobody ran: no launch, no exception, and therefore no
    "could not open it" dialog either. A tap on Open folder did nothing at all, on the one platform where the
    file is otherwise unreachable. There is now a `launcher(page)` wrapper that schedules it, and
    `tests/test_open_path.py` holds both the fixed shape and the broken one - the broken one asserts that
    passing the coroutine straight through schedules nothing and warns "never awaited", so the defect cannot
    quietly come back.
- Nothing else in the app calls a Flet coroutine: 49 async method names were scanned across every module, and
  the only hits were the five sites above.

## 2026-12-07 - the unit suite, sharded so a full pass can actually be watched ending

- The whole unit suite takes several minutes here, longer than one command window, so "the full suite is
  green" was never a claim anyone could watch being earned - and a suite nobody watches finish hides a
  failure behind a timeout sooner or later. `tools/units.py` runs it a shard at a time: files grouped so each
  group's measured cost lands under 80 s, each group's result recorded against the commit it ran on, and one
  combined line printed when the last shard of that commit is green ("430 passed ... across 5 shards on
  <head> ... the whole suite, every shard, same tree").
- A shard counts only for the commit it ran on, so changing the tree makes the shards stale and the claim
  honest. `run --budget N` spends one window on as many shards as fit and says which are still to come; a
  partial run prints "N of M shards green ... NOT a full pass" and exits non-zero, so it cannot be mistaken
  for the real thing.

- Two things the first version of that runner got wrong, both found by running it. It keyed shard results by
  position, so re-sharding after measuring moved files between groups and an old green answer could count
  towards a full pass for a different set of files; results are keyed by the file set now, and the partition
  is frozen for a commit. And a group that cannot finish inside the per-shard timeout is now **split in half
  and the halves run**, rather than being retried from the top on the next attempt: that is how a 90 s group
  became 49.6 s + 57.1 s + 1.2 s and finished. First whole-suite pass with it: 428 passed, 0 failed, 0 skipped
  across 5 shards on 977757e in 278.5 s.

## 2026-12-07 - the browser suite gets the same treatment, because 63 of 63 had gone stale

- The last whole-browser-suite number was 63 of 63, taken on an older commit. Two browser files have been
  added since, and both passed on their own, so "63 of 63" is true of the tree it was measured on and not
  true of the code now. That is exactly the claim the unit runner was built to stop, so the browser suite runs
  through the same tool: `python tools/units.py run --browser`, state in `.browser-state.json`, keyed by
  commit and file set, a group that misses the 90 s timeout split in half instead of being retried.
- The first browser group of five files did not fit 90 s and split itself, which is the runner behaving as
  intended rather than a defect. A whole browser pass on the current commit has not finished yet and is
  therefore **not claimed**. Until its combined line exists, the browser number for this tree is unknown, and
  saying "63 of 63" about it would be repeating the mistake.

## 2026-12-07 - the stand-in banner, the longest sentence the app shows

- "stand_in_help" is the longest string in the app (146 characters Arabic, 157 English) and it sits in a
  banner across the top of the Publish view. It had never been rendered. Now it is, at 360 in Arabic and 1440
  in English, on a seeded stand-in project: `/downloads/stand_in_banner_ar360.png`,
  `/downloads/stand_in_banner_en1440.png`.
- It is fine. At 360 the Arabic sentence wraps to four lines, right-aligned, inside the banner and inside the
  viewport; at 1440 the English one takes two lines inside the 760 column. Nothing clipped, nothing outside,
  the whole sentence present in both languages - asserted, not just seen, so the text has to survive whole.
- Two mistakes of mine on the way there, both worth recording because they are the same mistake twice. I
  typed the Arabic sentence into the test from the frame instead of from the source, and it differed by a
  tanween; and my first attempt at wrapping the English literal across lines dropped the spaces at the line
  breaks, so the assertion compared against a sentence with words run together. The literals are now generated
  from `gexocreator/core/i18n.py` rather than typed, and the coverage check joins adjacent literals before
  comparing, so a sentence wrapped across lines still counts as covered.
- The allowlist entry for `stand_in_help` is gone: the state is covered now, which is what the exact-equality
  comparison in `tests/test_i18n_coverage.py` exists to force.

## 2026-12-07 - where test_screens.py's 209 seconds actually go

- Asked whether the browser suite is slow because it waits or because it works. Measured with
  `--durations=0`: setup 0.1 s, call 201.7 s, teardown 7.5 s across 15 tests. The fixture is not the cost; the
  test bodies are.
- A throwaway test that boots the app and asserts nothing else took **8.35 s**. That is one boot: server,
  browser, first page load. Fifteen tests at that price is about 125 s of the 209 s - roughly 60 percent is
  starting up.
- The fixed sleeps in that file total 10.8 s over 15 tests (5 percent), so replacing sleeps with conditions
  would buy about ten seconds, not a hundred. The remaining ~73 s is real measurement: clicks, scrolls, node
  reads and frames.
- What would actually shrink it: reuse one booted app for the tests that do not need a fresh home, and resize
  the viewport instead of booting again per width. That is a refactor of the fixture, not of the tests, and it
  is not being done tonight.

## 2026-12-07 - the unreadable-project row's second line, at 360 in Arabic

`broken_hint` and `open_failed_help` are now asserted whole in both languages, and both are off the allowlist
(27 -> 25). The dialog's help sentence is fine at 360: 77 Arabic characters, four lines, inside the dialog and
inside the screen.

The unreadable-project row is not fine, and the frame shows it: `broken_project_ar360.png`, cropped 3x in
`broken_rows_after_x3.png`. The shortened name is `a-save-that-stoppe...scenes.json`, and at 360 it breaks
after the ellipsis, so line two reads (right to left) the hint, then the dot, then `scenes.json` at the far
left. The name's two halves end up on either side of the hint instead of staying together. The short name on
the row below it reads correctly, so this is specific to a name long enough to wrap.

Wrapping the name in a bidi isolate (LRI..PDI, the helper `isolate()` already in app.py) changed the render
by nothing - pixel-identical to before - so it is not an isolation problem. That patch was reverted rather
than kept as an unproven fix. Next attempt should give the hint its own line, so the name owns a whole line
and cannot be split by anything.

Fix, same day: the hint now has its own line (`short + "\n" + L("broken_hint")`). At 360 the name owns its
lines and nothing sits inside it - `broken_project_ar360.png` and `broken_project_en360.png` show the name
head, then its tail on the next line, then the hint. Row heights measured through the semantics tree: 80px
for the short name and 100px for the 52-character one at 360 in both languages, 80/80 at 1440. Both rows stay
inside the 800px screen (y 152 and 252), so the taller row does not push the list into a fold. The test gained
an English 360 case, since a long Latin name is the easier way to reach the wrap, and now asserts that neither
row falls below the bottom of the screen.

## 2026-12-07 - the demo switch (allowlist 25 -> 24)

The allowlist entry read "the banner for an install with no API key". It is not a banner: it is a switch on
the new-project form whose state decides whether the script and the voice are real. The new test opens the
form in a fresh home with no key and asserts the label whole in both languages, that the switch reads on
(`aria-checked`), that the label fits the 360 viewport and the 760 column at 1440, and that it stays on one
line. `demo_switch_ar360.png` shows it: one line, switch on, beside "start with a hook".

The same frame shows `hook_first` - "ابدأ بجملة جاذبة (هوك)" - also rendered and still on the allowlist. That
is the next one, and its frame already exists.

The hook switch, same screen, allowlist 24 -> 23. 38 characters in English, 22 in Arabic, on by default, and
the frame shows it on one line at 360 in both languages (`hook_switch_en360.png`, `hook_switch_ar360.png`).
The English 360 case exists because a long Latin label is the easier way to reach a wrap, and its absence was
the gap the earlier chunk's test had.

## 2026-12-07 - the undo bar after adding a scene (allowlist 23 -> 22), and a dead string

`scene_added` is now covered: tests/browser/test_scene_edits.py opens a seeded project, goes to the scene
editor, taps Add scene, and asserts three things - the project file really gained a scene (2 on disk), the
undo bar says so, and the bar's Undo takes it back (1 on disk again, bar gone). Three cases: 360 Arabic, 360
English, 1440 English. `scene_added_ar360.png` shows the bar: "تمت إضافة مشهد" with the Undo button beside it,
inside the 360 viewport.

Two things the frames showed:

* every structural edit re-renders the whole edit view, and the view comes back at the top. A user who was at
  the bottom (where Add scene lives) is thrown to the top and has to scroll back. ~~Not fixed~~ FIXED in
  43d3849 (recorded 2026-12-07, re-checked 2026-12-14), which keeps the offset across the rebuild; the
  section "the scene form keeps its place" below is that fix, and tests/browser/test_edit_scroll.py measures
  it at 360 in both languages.
* `last_scene` is dead code. The delete button is built with `disabled=len(scenes) <= 1`, so with one scene
  left the tap never fires `del_scene` and the message never appears; tests/test_ui.py:718 asserts that
  disabled state. Its allowlist reason ("the delete path is unit-tested, the message is not asserted") was
  therefore wrong. The entry now says it is unreachable, and the choice is either to make the button live so
  it explains itself, or to delete the string and the branch with it.

## 2026-12-07 - the credential dialog's help line (allowlist 22 -> 21) and the last scene (21 -> 20)

`link_help` is covered by tests/browser/test_link_dialog.py: the publish view's Link account button opens the
dialog, and the test asserts the help sentence whole, inside the viewport, inside the dialog's own box, and
that Cancel closes it. Three cases (360 ar, 360 en, 1440 en). `link_dialog_ar360.png` shows it: the sentence
sits under the two fields, inside the card.

`last_scene` is now reachable, on the parent's decision. The delete button on a scene row no longer carries
`disabled=len(scenes) <= 1`; the rule stays in `del_scene`, which refuses and says why. A disabled widget is
not a guard - it covers one caller and nothing else - so the enforcement is logic and the UI only explains.
tests/test_ui.py's pinned test now asserts the button is live, the tap says "Keep at least one scene.", no
confirmation opens, and the project file still has its scene; tests/browser/test_scene_edits.py renders the
same state at 360 ar and 1440 en and asserts the sentence on screen and one scene on disk.

The coverage guard caught a stale entry of mine: `link_help` was still on the allowlist after its test landed,
and the exact-equality comparison failed until it was pruned. That is the guard doing its job on its author.

## 2026-12-07 - the scene form keeps its place across a structural edit

Every structural edit rebuilds the whole edit view, and a rebuilt scroll view starts at the top, so Add
scene, delete and move - all of them at the bottom of a long form - threw the user back to the top after
every edit. The form's Column now reports its offset (`on_scroll`), the offset is kept in the page state, and
render() scrolls the new view back to it 0.35 s after the update, because the scrollable element is not in
the DOM until the frame that draws it has landed.

tests/browser/test_edit_scroll.py measures it at 360 in both languages: three scenes, scroll to the bottom,
read scrollTop, tap Add scene, read it again. Measured 935 before and 935 after with scrollHeight growing
1531 -> 2049, and the frames (`edit_scroll_before_ar360.png`, `edit_scroll_after_ar360.png`) show the same
scene block in the same place. The test fails on the old build (both cases) and passes on this one.

~~Known cost, not fixed: with the scroll preserved, the undo bar - which lives at the top of the form - is now
off screen after an edit made at the bottom, so the "Scene added" message is not seen.~~ FIXED in 7b4485a
(recorded 2026-12-07, re-checked 2026-12-14): the bar is painted in `page.overlay` with left/right/top
insets, so it is on screen wherever the user is. The generic "Done"
bar at the bottom still confirms something happened. Making the undo bar a fixed overlay is the next step
for that, so the message and its Undo are visible wherever the user is.

Same chunk, second half: the undo bar is now an overlay, not the first thing in the scrolling column.

Keeping the scroll offset alone was a trade, not a fix: the bar lives at the top of the form, so after an edit
made at the bottom the user kept their place and lost the undo. Measured on 43d3849 (scroll restored, bar in
the column) the bar sits at y=-801 on a 800px screen - off screen. It is now painted into page.overlay under
the app title, at any scroll position, and render() drops the previous one before painting a new one.

The test now asserts both halves at 360 in both languages: scrollTop kept, and the undo message on screen
(0 <= y and y + h <= h). The bar assertion fails on 43d3849 with y=-801 and passes now.

## 2026-12-07 - the gate misread its own output, and now does not add up to a lie

The whole unit suite, run whole, failed three tests four partial passes had missed (tests/test_ui.py's
has_text and button only walked page.controls, so the undo bar - moved into page.overlay - was invisible to
them). Worse, tools/units.py read pytest's summary with a pattern that expects "N passed" first; pytest writes
"3 failed, 272 passed", so that shard was recorded as 272 passed and 0 failed. A gate that misreads its own
output produces confidence exactly where confidence is wrong.

Fixed: counts are read individually in either order; a non-zero exit with no counts still fails; the runner
measures one file at a time before planning and stores each file's own seconds keyed by a hash of its bytes;
an edited file is assumed to have grown (x1.35) rather than kept at its old cost; browser files start at 40 s,
not 15; and the summary now checks that every file in the suite sits inside a shard that recorded a green, and
prints "N file(s) are in the suite but inside no recorded shard" with exit code 3 when they do not.

Unit half on b905101: 428 passed, 0 failed, 0 skipped across 4 shards in 265.2 s. Browser half: open - 21
files must be measured once before shards can be sized, and that is ~15 minutes of Chrome boots.

## 2026-12-07 - the runner adapts to a heavy file instead of the suite adapting to the runner

The window is 112 s because a single command here is capped at 120 s: it is a consequence of how the work is
run, not of what the tests need, and it cannot be raised. So the harness changed, not the tests.

A file that cannot finish in one window is now split by pytest test id and its parts are run as separate
groups - the file stays one file, the parts are how it gets run. A file heavier than the measuring window
(85 s) is recorded as "heavier than a window" rather than left unmeasured, so it gets a shard of its own and
splits when it runs. Nothing in the suite is cut in half by arithmetic.

Measured so far (per-file seconds, stored keyed by a hash of each file): changes_show 95, publish_edges 80,
demo_switch 65, publish_fold 63, edit_scroll 57, link_dialog 57, first_run 43, open_failed 43, line_breaks 42,
broken_project 33, fallback_notice 33, row_cluster 31, last_row_clears_the_nav 15, settings_form 31, and four
files heavier than a window: scene_edits, schedule_words, screens, snackbar_scroll.

**Rule: size a timeout for the report, not for the work.** A window that ends exactly when the work would
have ended leaves no room for the line saying what happened, and a call that prints nothing reads as nothing
to report rather than as a failure. Both of this runner's quiet failures came from that: a shard timing out at
112 s inside a 120 s call, and a summary parser that read "3 failed, 272 passed" as a pass. Whatever runs a
long job must have room, in the same call, to say how it went - and must say something even when it says
nothing happened.

## 2026-12-07 - what a green is keyed to

A green used to be keyed to HEAD, so a one-line docs commit threw away 27 minutes of measured work. It is now
keyed to a hash of the tree's contents, and the default is that everything counts: every tracked file is hashed
by path and content, and only an explicit exclusion list can make one stop counting. Keying to a whitelist
(tests/, gexocreator/) was the alternative and it is worse - a config file, a fixture or a new package
directory would leave an old green standing, and the gate would be green about code it never ran.

The exclusion list is three entries, printed with every result: `docs/`, a root-level `*.md`, and the two
state files. A blanket `*.md` was the first version and it is a silent green waiting to happen - the day a
template, a fixture or a changelog the app reads becomes markdown, behaviour changes and the key does not.
`tests/fixtures/README.md` therefore counts, and only the repo root's own notes do not. Each one is a claim that changing that file cannot change what a test does. Verified by
hand: touching `gexocreator/core/i18n.py` changes the key, reverting it restores the same key, and this
paragraph - a docs-only change - leaves the key untouched.

## 2026-12-10 - the 50px under a confirmation bar is a published-extent dip, and the app cannot see it

Measured at 1440x900 on the publish list, frame by frame, with a requestAnimationFrame sampler reading the
list's own semantics element and, in the same run, an instrument inside the app recording what its scroll
handler was told.

**The trigger is any change to the overlay, not the bar.** A container with no content, no drawing and zero
size, appended to `page.overlay` and removed two seconds later, produces exactly the bar's sequence:

    664, 1369, 705   ->   614, 1319, 705   ->   614, 1353, 705   ->   614, 1369, 705

on the add and again on the removal, the same 50 and the same 16. The bar's own box is 44px tall at y776
from the frame it appears to the frame it goes, and it is not in the tree at all during the removal
sequence, so the bar's layout space is not the cause and the dip is not 44.

**The dip is symmetric and universal; the visible move is not.** With the list parked at 0, the extent dips
by the same 50 on both the add and the removal and the offset does not move, because there is nothing to
clamp. The defect is therefore "an overlay change while the user is within 50px of the end of a list" -
which is where a user is after they have finished reading one, and where Schedule lives.

**The children do not move.** At scrollHeight 1319 the list has the same 62 children, summing 2430, with
byte-for-byte the same individual heights as at 1369. The extent is not the sum of the children (2430
against 1369) and was never derived from them, so nothing shrinks and nothing drops out.

**The app never sees it.** Aligning wall-clock milliseconds on both sides: the dip begins at the same
millisecond as the overlay's `update()`, and between that update and the removal two seconds later the app's
scroll handler receives zero events. Its last events all report `max_scroll_extent` 663.5. The app's model
holds the list at its end throughout, which is why a `scroll_to` aimed at that offset is discarded as a
no-op: the model already holds the value it would ask for. Every restore written against this defect was a
correction applied from the wrong side of that boundary.

Two readings that look alike and are not: the one-to-two frames where the paint really does move 50px (the
pixel instrument catches exactly the frames whose DOM reads 614), and the 614 that persists afterwards when
nothing restores it (byte-identical frames, a wheel that moves it 0px). The first is the artifact; the
second is a stale mirror.

Recorded for whoever writes the next marker: the framework's own scroll events arrive 3 to 4 frames after
the app's `update()`, not inside the same frame, so a one-frame boolean would miss them and a suppression
window would have to be about 3 to 4 frames wide - a measured number, not a chosen one.

The red in `tests/browser/test_snackbar_scroll.py` stays as it is: it names this defect, and an intermittent
red that names a race is telling the truth.

## 2026-12-10 - why the overlay dip is a stated limit, and what a mitigation would cost

Three candidates were measured against the dip and only one survives, and it is not shipped.

**A republish (an unconditional `scroll_to(offset=-1)`) fixes most of it and fights the user.** Issued
immediately after each structural change it removes the add's 50 from the published extent entirely and
leaves the drop with a single frame at 50; the stale 614 afterwards is gone. Against that, with the user
wheeling away from the end one step at a time, the trace reads 664, 664, 544, 544, 544, 544, 544, 664,
614, 614, 494: a 120px jump against the direction the user is moving, at 70px from the end, where the
defect is not even visible. It fires in the one place it cannot help and does the most harm there.

**Conditioned on the viewport being at the end, the user's scroll survives.** The same trace with the
condition reads 664, 664, 544, 544, 544, 544, 544, 424, 424, 424 - no snap in 214 frames - because the
app was not at its end and so did nothing. At the end the condition fires as before: the add is clean and
the drop still publishes two dipped frames (1319 then 1353).

Two things stop that from being shipped. The condition reads `scroll_state["at_end"]`, which is written
only by a scroll event - the same stale-stored-value fault this file has recorded three times today - so
it is right for a user's scroll (which fires events) and can be wrong for the framework's own pull
(which does not). And after the drop the offset is clamped, which makes `at_end` false, which suppresses
the very republish that would repair it: measured, the offset stayed at 614 for the rest of the run. In
the real app that repair already happens because the drop path calls `keep_scroll_position`
unconditionally, which is why the wheel test after a confirmation measures offset delta 200 and paint
shift 200.

**What the app does today, and why it stays.** No republish is shipped. The dip is a stated limit: an
overlay or any other structural change to the widget tree, while the user is within 50px of the end of a
scrolling list, publishes a one-to-two-frame extent 50 short, the browser clamps to it, and the paint
moves by 50 for those frames. The app cannot observe it (zero scroll events), its attachment point does
not matter, the list's children never change, and the only mechanism that shrinks it either fights the
user's scroll or depends on a value that is stale exactly when it matters.

In-place content updates are clean - typing into a field leaves the extent at 1369 across 227 frames -
so the design rule that follows is to keep the tree stable and update content in place, and to treat
add/remove of widgets in a long list as the operation that carries this cost.

### What a push needs, and why a partial browser run is not a pass

Both gates run on ONE tree. Units is the whole suite in one pass. The browser gate is eighteen shards of
roughly one window each, because a browser test boots its own Chrome and this box has **1 core and 1 GB of
RAM** (`nproc`; `MemTotal` in /proc/meminfo). Two Chrome instances at once on that would not shorten a
window - they would lengthen it on the single core and swap on the memory - so the shards run one at a time
and a full browser gate takes several runs, not one.

That makes "wait for a full browser gate before any push" a rule nothing can satisfy while fixes are still
landing: the gate is keyed to the tree, every commit moves the tree, and every commit therefore restarts the
gate. The policy that replaces it, decided 2026-12-10:

- A push needs units closed on the tree being pushed, plus a browser run on that same tree that is green on
  every shard it reached and has no off-list red. The known-reds list may carry a red, named.
- A partial browser run is reported as "N of 18 shards green, NOT a full pass" and never as a pass. That
  wording is the gate's own and it is not softened in a report.
- The full browser gate then runs against main, and a red there is fixed like any other.

A docs-only commit does not move the tree key (docs/ is in the key's exclusion list), so writing rules down
while a browser gate runs is safe. A commit to code or tests is not: it discards every measured browser shard
by design, because the runner itself decides what a green means.

### A known red has a stable cause and an unstable measurement

The registered red on the snackbar test says the overlay's removal re-derives the scrolling list's extent for
one relayout pass. That cause is stable; the number under it is not. Two runs of the same file on the same
tree reported a 55 ms clamp held for 3 frames and a 9-frame move, and earlier runs ranged from one frame to
ten. So the cause is what the entry registers, and any single run's frame count is an observation, not the
red's definition. Anyone tightening the entry to a threshold read off one run would be registering the
machine's mood.

### The shard-green rule is single-implementation by inspection, not by test

2026-12-10: the rule had two implementations. `_group_green` counted a shard whose only failure was a
registered known red as done; a nested copy inside `main()` still required `returncode == 0`, and the copy was
what decided which shards ran. The gate therefore re-ran a shard its own summary counted as green, twice, at
79.9 s a window, and no test could see it because the copy was unreachable from a test.

The copy is gone - `main()`'s `green()` now calls `_group_green`, and `grep` finds the rule once. That is
single-implementation **by inspection**: a test covers `_group_green`, and nothing tests the loop's use of it,
because the loop (`ensure`, and the closures around it) is still defined inside `main()`. So the durable
evidence for this rule is the extraction, not the log line in fb2e2cb's message. Extracting the loop's
decision helpers into module-level functions is the next change of this kind; until it lands, treat this
section as the record that the guarantee is weaker than it looks.

### The registered red's cause sentence was wrong, and two cheaper fixes are now measured out

2026-12-10, after the browser gate closed carrying one registered red. Three measurements, in the order they
were made, because the first two rule out fixes that looked obvious.

**The viewport does not move; the content extent does.** The sampler records `[scrollTop, scrollHeight,
clientHeight]` every frame. Through the dip the content height reads 1319, then 1353, then 1369, while
`clientHeight` is 705 in every frame and the offset sits at 614 = 1319 - 705. So pinning the list's viewport
cannot fix this, and any plan that starts there is a fix in appearance only.

**The dip is not the bar's height.** The registered cause said the bar's semantics node is published inside
the list's subtree, which would make the 50px the bar's contribution. Making the bar 16px taller (padding
12 -> 20) left the dip at exactly 50px, one frame at 0.22 s, unchanged. A node contributing its own height
would have moved the dip by 16. What this file has said since 09:09 stands and is the honest sentence: the
50px is a property of flushing the page, not of the bar, the dialog or the overlay - a zero-size contentless
container in the overlay reproduces it exactly. The cause sentence in tests/known_reds.json is being replaced
with that, and the entry goes with the fix.

**Reusing one overlay container does not help.** Creating the bar once and showing or hiding it by setting its
content and `visible` flag, instead of appending and removing it, leaves the same 1319/1353/1369 series - the
framework re-derives the extent on a content swap too - and made the visible symptom worse: 233 frames at 614,
held 4059 ms for the whole life of the bar, against 2 frames of 50px for the baseline on the same tree.
Reverted. The lesson recorded above ("in-place content updates are clean") was measured on the list's own
content, not on the overlay's subtree, and does not generalise to it.

So a fixed item extent is the next lever, and it is justified by those three measurements rather than assumed:
nothing cheaper removed the dependency. Before it lands, the tallest row in both languages has to be measured
on this tree, because the rows carry Arabic subtitles that wrap and a fixed extent below the tallest clipped
row trades a 50px flicker for clipped text.

## A window that never reported is not-run, and it says which kind

Three states, no fourth: green, red, not-run. A window that started and never reported is not-run, and the
runner says which of the two ways it happened, because they are different facts about the machine and a
reader needs to tell them apart:

- `killed by signal 15, which is the window's timeout` - the command cap reached the window and it was
  asked to stop. Its SIGTERM handler writes the record and prints the line before it dies.
- `process N is gone and recorded no result (SIGKILL, or the box dropped it)` - the process vanished with
  no chance to write anything. The reader does not depend on the writer having been polite: it looks for
  the process and reports that it is gone.

Both are proven on real events on 2026-12-10, not only in tests: the first while measuring
`test_scene_edits.py` and `test_screens.py` at the 120 s cap, the second when a paused box took a window
with it. Neither is counted as a red and neither is counted as an absence. The record carries the window
kind, the tree, the start time, the pid and the reason, and it is cleared by the next window that reports,
so a stale line is printed once rather than kept forever.

## The files over 60 s, and why splitting them waits

Measured on tree-184cb227fde4, 2026-12-10, all 34 browser files: `test_switch_offer.py` 95 s
(unmeasurable - heavier than one window, killed at the cap), `test_screens.py` 95 s, `test_ar_card.py`
92 s, `test_snackbar_scroll.py` 83 s, `test_schedule_words.py` 75 s, `test_changes_show.py` 69 s,
`test_scene_edits.py` 66 s, `test_fallback_notice.py` 62 s. A file at 60 s still fits the 95 s cap on a
machine 1.6x slower, so 60 s is the line.

Splitting any of them on purpose is a later decision, not part of this pass: the partition is frozen while
the shards are being closed, and a file that changes size mid-pass changes the partition it was cut for.
They stay as they are until all 21 shards are green.

## The 21 shards and the arithmetic behind them

Measured on tree-184cb227fde4, 2026-12-10: 34 browser files summing **1324.4 s**, planned against a **70 s**
target per shard (window 95 minus 15 for the shard timeout, minus 10 for the summary). Eleven shards are one
heavy file alone, because a second file would push the load past the target; the other ten pack small files:

| shard loads, heaviest first | |
| --- | --- |
| single heavy file | 95.0, 94.9, 92.1, 82.9, 74.9, 69.8, 68.8, 66.0, 65.5, 62.4, 62.1 |
| packed | 59.4, 57.9, 53.7, 53.2, 51.1, 47.2, 44.3, 43.1, 40.5, 39.6 |
| sum of the loads | 1324.4 s - equal to the sum of the measurements |

The two sums being equal is the point of the table: nothing was invented to fill a shard and no file was
dropped from the plan. `test_switch_offer.py` carries 95 s as a placeholder because it is heavier than one
window; it is the one load above the cap, and it runs as two parts cut from its six ids.

## Two lines the runner owes, batched on purpose

1. **The plan should print its own sum.** The 21 is a number a reader has to trust; the loads and their sum
   are the arithmetic that produces it. Today that arithmetic lives in the state file and in this table.
2. **A green preflight should say so.** `runner_preflight()` runs the runner's own `tests/test_units*.py`
   before any measurement window and a red stops the run in seconds, but on success it prints nothing - so a
   log cannot tell "the runner's own tests ran and passed" from "nothing ran". The skip line for a tree with
   no runner tests is distinct and correct; the green case is silent, which is the same defect one step
   quieter. Checked-and-green and not-checked must not read the same in a log, and right now they do.

Both are changes to `tools/units.py`, which is tracked and not in `IGNORED`, so either one moves the tree key
and discards every measurement and every green shard: a re-measure is about twenty minutes of windows before
any shard can run again. Landing them alone pays that cost for the notes. Landing them with the next change
that has to move the key anyway - a red a shard finds, a real fix - pays it once instead of twice. So they
are batched deliberately with that change, not forgotten, and the numbers they would print are recorded here
until then.

## Green, previously red once, cause unknown - not a pass

`tests/browser/test_ar_card.py::test_the_arabic_spent_voice_card_fits_at_360` went red once on
tree-184cb227fde4, in shard 3/21 part 1 at 21:52-21:53 on 2026-12-10: 2 passed, 1 failed, 21.6 s. It has been
green on the same tree six times since: the same three ids as a group twice (61.3 s, 61.9 s) and the single
test alone four times (49.18 s, 49.10 s, 48.95 s, 48.51 s).

The gate records it as green. It is not a pass. The honest line is **green, previously red once, cause
unknown**, and it stays that way until the cause is named. Re-running a red until it goes green and then
calling the shard passed is the gate laundering a red into a green, which is worse than the red: a red says
look here, a laundered green says there was never anything to look at.

What is left of the failure is the frame, `docs/frames/ar_spent_voice_card_red_2026-12-10.png`: 360x800, RTL,
the spent-voice card at the top with its action inside it and nothing visibly clipped. The assertion text was
not kept, because a red shard prints counts only - owed line 3 below. So the cause cannot be recovered from
the gate's own record, and the id itself had to be read off the screenshot's filename.

Hypothesis, not a finding: the red landed in the first window after the box resumed from a pause (the window
ran 21:52:58 to 21:53:34, the resume notice arrived at 21:53:34), so a cold box may paint slower than the
settled state the test measures. That is the same family as the mid-animation 43.832, and the answer there
was to wait for the settled state rather than to loosen the assertion. The assertion is not loosened.

## An untranslated label: "Telegram channel"

Found by eye in the frame above, at 360 in an Arabic RTL page: the section header reads "Telegram channel" in
Latin directly above the Arabic "جزء التصدير". The screen is otherwise Arabic, so the label is a defect of
the kind he notices by eye. Exact string: `Telegram channel`. Source: the platform label in
`gexocreator/publish/platforms.py` (`Platform("telegram", "Telegram channel", ...)`), used as a raw label
rather than through the catalogue. Frame: `docs/frames/ar_spent_voice_card_red_2026-12-10.png`.

Recorded as its own item. It does not ride with the fit work, and it is not part of the three owed runner
lines. Three tests also assert the literal string - `tests/test_ui.py` (twice), `tests/browser/test_wide_column.py`,
`tests/browser/test_schedule_words.py` - so a fix moves the tree key and those assertions move with it.

## The counts line must separate a registered red from a new one

Shard 4 part 1 prints `1 passed, 1 failed` and that is the whole story it tells. The failure there is the
registered snackbar red; a new red appearing in the same shard on a later run prints the identical sentence,
and the only reader who could tell them apart is one who remembers. That is the same wall as a not-run with no
date: a fact with no owner and no expiry is a fact the next person has to re-derive.

So the line names both halves: `1 failed: 1 registered (<id>), 0 new`, and the registration carries why it is
allowed and the date on which it stops being allowed. A registered red that never expires is a red that was
quietly reclassified as acceptable.

This is the fourth owed runner line. It rides with the other three (the plan's sum, the green preflight line,
the failing id and assertion on a red) in the next change that has to move the tree key.

## Why the untranslated label survived: three tests pin the English

The reason "Telegram channel" outlived an Arabic screen is not that nobody looked. Three tests assert the
literal English string - `tests/test_ui.py` (twice), `tests/browser/test_wide_column.py`,
`tests/browser/test_schedule_words.py` - so the string has an owner that keeps it green. A test that asserts
the current value of the thing it is supposed to check has taken the defect's side, and it will keep
reporting green while the defect stands.

When the label is fixed, those three assertions move to the Arabic and assert the translation, not whatever
string the code happens to hold. The fix moves the tree key, so it is batched with the next key-moving change
and may carry the four owed lines with it if the timing works; if it does not, the fix lands alone and the
lines wait for their own change. A batch of five is not a reason for none of them to land.

## A red's proof must not live in a record that gets rewritten

The red that cost the most on 2026-12-10 was not the red itself. `test_the_arabic_spent_voice_card_fits_at_360`
went red once in shard 3 part 1 and green on the re-run, and the green replaced the shard's record - so the
assertion, the frame's own text and the only evidence of the red went with it, and the shard now reads as a
plain pass. A value that outlives the thing it measured is a lie; so is evidence that a later green can erase.

So the red record is append-only, and its key is (tree, test id). A later run ADDS a resolution to it - green
at this time, on this tree - and never replaces the evidence. A red proven once stays proven, with its frame
and its text, whatever the next run says. The reading of such a record is then two facts, not one: it failed
here, and it has since passed there.

This is the fifth change owed to `tools/units.py` and it moves the tree key like the other four.

## The sum and the attribution walk one tree of records

Shard totals walked a split group's parts; the known-red attribution walked only the top-level key, and a
split group has no record of its own. The gate therefore printed "1 FAILED of 129 across 21 shards - not a
known red: a red with no test id" while the id and the assertion sat one level down in the part's record. One
function reading the same records two different ways is how a gate tells the truth about a total and
nonsense about the same failure in the same sentence. Fixed on 2026-12-10 (43dd333) with the red proof in
`tests/test_units_known_reds_split.py`, and the rule it leaves: whatever the totals read, the verdict reads.

## The harness does not reap its Chrome children, and the check is a condition, not a count

Swept on 2026-12-11 after a night of gate work: two orphaned `python -m gexocreator.ui --web` servers were
killed, and the box carried 173 chrome processes of which 170 were zombies, 293 defunct processes in total.
The servers were the visible leak; the zombies are the one no test reports. A harness that does not reap its
children accumulates a number that shows up later as failures with nothing to do with their cause.

The fix belongs in `tests/browser/harness.py`, which is part of the tree key, so it lands with the next
key-moving change.

The check is a condition, not a count. Counting from outside an hour later tells you the damage after it is
done. The teardown asserts that every child the harness started is reaped, and it fails loudly at the first
one left behind - so the run that leaks is the run that says so, while the frame and the log that explain it
are still in front of the person reading.

## The runner lines: what landed, what is still owed

The batch was named rather than numbered, because a bare number cannot be checked against anything. As of
2026-12-11, on the commit that carries this section:

- **The plan prints its own sum.** Landed. Every window prints `plan: N shard(s) from M entr(ies) - loads sum
  Xs, K whole file(s) measured at Ys, target Zs a shard`. Red proof: the line removed, the test that asks for
  it fails, the line restored.
- **A green preflight says so.** Landed. `runner_preflight()` returns `preflight: the runner's own tests ran
  and passed (N file(s)) - the runner was checked, not assumed` instead of an empty string, and the run prints
  it. The skip line for a tree with no runner tests stays distinct. Red proof: the test that asks for the
  green line failed against the empty string it used to return.
- **A red prints the failing id and its assertion.** Landed earlier (`_failure_detail`), and now also on the
  split-part branch, which printed neither.
- **The counts line separates registered from new.** Landed. A failing shard prints
  `shard N/M: 1 failed: 1 registered (<id>), 0 new`, and says so out loud when there is no id at all, and
  when more than one test failed and only the first id is recorded. Red proof: `_reds_line` did not exist,
  and the test that asks for both halves failed.
- **The red record is append-only, keyed by (tree, test id).** Landed 2026-12-11. Every recorded shard result
  appends one line to `reds.jsonl` beside the state file: a red carries the test id, its assertion message and
  the shard's last line; a green carries the counts. Nothing rewrites a line, so a later green is a new line
  and never a replacement - which is what the shard record does, and how the ar_card red's assertion text was
  lost on 2026-12-10. Red proof: the three tests in `tests/test_units_red_record.py` failed against a runner
  with no record at all, and the fourth test in that file states the defect as the mechanism - the shard
  record keyed by the group, the later green writing the same key, the message gone.
- **The harness reaping condition in teardown.** Landed 2026-12-11. `tools/reap.py` reads what the app server
  owned before it dies (once the parent is gone its children are reparented and no longer answer to
  `pgrep -P`), and `assert_reaped` polls for two seconds and then fails loudly on the first child still
  running. A zombie is not counted: it holds no port and no memory, and the defect is a process still doing
  something. The wiring is proven on a real app server in both shapes: started so that it owns a child, the
  teardown fails naming `pid 1645 (sleep 300)`; started clean, it passes with zero children. The unit proofs
  are in `tests/test_reap.py`, and two real browser cells (`test_boot_only.py`, `test_last_row_clears_the_nav.py`)
  pass with the new teardown, so it does not fire on a clean cell.
- **A registration has an expiry, and the verdict reads it.** Landed. `known_reds_verdict` takes `today` and
  returns `expired` for a registration past its date OR carrying none, and `main()` stops the gate with the
  entry named. The snackbar entry now carries `expires: 2026-12-24` and the reason that date exists. Red
  proof: three tests, run before the change - a listed red with no expiry was accepted, a red past its expiry
  was accepted, and `today` did not exist as an argument.

## A partition cut from measurements is frozen; only a guessed one is rebuilt

Measured 2026-12-11 on tree-3cd5e19a3928: the units gate could not get past 2 of 4 shards green, and the
reason was a rebuild that fired on every window. The condition was "no file is left to measure", which is
false while the tree is being measured and true forever afterwards - so after the measurement closed, every
window re-packed the files from costs that were still being refined, the groups' keys changed with the
packing, and the green shard records under the old keys stopped counting. The plan line showed it plainly:
241.9 -> 230.7 -> 232.3s, and the progress went from 3 of 4 shards green back to 1 of 4.

It is not the drop-split path: `_whole_measurement` returns None for any group that is not a single file, so
that path cannot fire for a group of three. The rebuild was upstream of it, in `main()`.

The fix is one flag: a partition built while any file is still unmeasured is marked `partition_from_guesses`
and may be rebuilt exactly once when the real numbers arrive; the flag, not "nothing is left to measure",
decides. The rebuild prints `plan: partition rebuilt once from real measurements - N shard(s)`, so a reader
sees it happen once rather than inferring it from a moving plan line. Red proof: with the old unconditional
rebuild restored, `test_the_partition_is_not_rebuilt_on_a_second_window` fails on the second window; with the
flag it passes.

Two related facts, recorded because they were checked and are already true rather than because they changed:
the whole-run observation is keyed to the tree by construction - it lives in that tree's `durations` record,
with the file's hash, so it dies with the tree - and the fit line already prints the overhead as measured
arithmetic: `fit: <file> does not fit: 67.0s measured + 15.2s measured boot against a 88s timeout`.

## The phrase rule was missing from the caption wrap; the path does not reach it today

The phrase rule - a preposition, conjunction or single-letter particle carries nothing on its own, and a bare
noun followed by a definite one is one construct - lived in the cover path and in the balanced caption pass,
but not in the greedy wrap, which is what a caption falls back to whenever the balanced pass finds no
widow-free split. That gap is real and now closed: `_wrap` ends the line a word earlier when `bound_break`
rejects the cut, and `tests/test_caption_phrase_break.py` pins it (two tests failed before the change, the
fit guard and the English-unchanged test passed then and still pass).

**What is NOT established, and was claimed too quickly on 2026-12-11:** that a viewer has seen this. Driving
`_caption_lines` directly with an eighteen-word chunk broke phrases at every width tried - "في" before
"القاهرة", "على" before "الشاطئ", "يوم" before "الجمعة" - but the real path never produces that chunk:
`_caption_chunks` caps a caption at 5 words in landscape and 7 in portrait, and folds a one-word stub into
its neighbour. Driven through the real chunker on four realistic Arabic sentences, both aspects, the real
box (604.8px and 3 lines in portrait, 1075.2px and 2 in landscape) and the real fonts, the count of captions
that end a line inside a phrase is zero, before the fix as well as after.

So this is a guard, not a repair: the rule now holds on the path a caption takes if the word cap is raised,
the box narrows, or a longer clause reaches the wrap by another route. It is written down this way because
the first version of this section said the phrases were "burned into the video", and that claim came from
calling a helper with input the app cannot hand it.

## The fit decision carries a margin, because the boundary sat inside the noise

Measured 2026-12-11: test_switch_offer.py came out at 94.3s against a 95s window on one run and 95.0s on the
next, so the same tree split the file on one run and ran it whole on the other. A threshold read off a single
sample puts the decision inside the measurement's own variance, which is the same defect as the rebuild: the
partition must not depend on which run measured it.

`_fits_window` now requires the whole run plus its boot to land inside `FIT_MARGIN` (0.97) of the window.
97% rather than nine tenths, because a margin that is too wide overturns fits that were measured succeeding:
78.7s whole plus 3.4s boot against an 85s window (96.6%) ran whole and passed, and it stays a fit here, while
94.3s against 95s (99.3%) does not. The cost was measured before the change landed: of the 34 browser files
on tree-3d1ee1a7401e, exactly one changes verdict at a 95s window - test_switch_offer.py at 94.6s - so the
price of the margin is one split, not a partition that fragments.

Red proof: `test_a_measurement_near_the_window_is_treated_as_over_it` failed before the change (94.3s against
95s was called a fit) and passes after; the two boundary assertions in `tests/test_units_split.py` moved with
the boundary, and their subjects - a measurement with no room for the boot is not a fit; a fit that was
measured succeeding stays a fit - are unchanged.

## A scheduled post records the zone it was promised in

The queue stored `when.isoformat()` from a naive datetime parsed out of the text the user typed, and `run_due`
compared it to `datetime.now()` - both bare wall clocks. So an item never said which zone it meant, and the
comparison only held while the machine's zone stayed put. Egypt moved back onto DST in 2023, so a post
scheduled across a shift fires an hour off, and afterwards the record cannot even be read to say which
promise was made.

Measured 2026-12-11 on the real path the Schedule button takes (`strptime("%Y-%m-%d %H:%M")`, then
`scheduler.add`): the stored `when` was `2026-12-11T15:00:00`, no offset at all.

Now `add` records the zone - a naive time is read as this machine's local time, which is the clock the user
was looking at when he typed it - and `run_due` compares instants, reading an older item with no offset as
local. Three assertions in `tests/test_ui.py` that pinned the bare string moved to `_scheduled_when`, which
checks both halves: the clock the user typed is still there, and an offset is recorded with it.

Red proof: `tests/test_schedule_zone.py`, written first - the stored-time test failed on the bare clock
(`'2026-12-11T15:00:00'`, tzinfo None) and passes now; the due-by-instant test passes before and after,
which is the point of keeping it as the guard.

## A pack whose video is gone used to look like a pack

`export_pack` copies the video only when the file exists, and writes `caption.txt` and `spec.json` either way.
So a project whose video was deleted, moved, or never rendered produced a folder that looks like a pack - the
folder exists, the caption and the spec are in it - with nothing to post, and `publish()` reported
"exported". The reminder then told the user to post it by hand, and the folder he opened had no video in it.

Measured 2026-12-11 on the real path, `manager.publish` for an unlinked platform: status "exported", the pack
folder returned, `checks=[]` - nothing anywhere said the file was missing.

`spec_checks` now returns `{"kind": "video", "missing": True, "path": ...}` when the packed video is not on
disk, `spec_warnings` turns it into a sentence, and `spec.json` carries it with the other warnings. The screen
learned the kind too: `warn_video` exists in both languages and the export line's mapping sends `video` to it,
because a check the screen cannot render is a check the user never sees - the mapping used to fall through to
the length wording for any unknown kind.

Red proof: `tests/test_pack_missing_video.py`, written first - the missing-video test failed with `checks=[]`
and passes now; the two guards beside it (a pack that has its video says nothing, and both languages can say
the sentence) passed then and still pass.

## 2026-12-13 - both gates closed on 5279118, and what test_screens.py's timeout really says

Browser gate on tree-56b2956d9831 (5279118): "1 failed of 132 across 18 shards on tree-56b2956d9831
(5279118) - every one of them a registered known red, not a pass", rc=0, all 18 shards in the same pass,
1405.1s of loads. Units on the same key: 728 passed, 0 failed, 0 skipped across 6 shards, 728 of 728 tests
counted. The only red is the registered snackbar one (expires 2026-12-24), 0 new.

### test_screens.py: a measurement timeout is not a property of the file

This file has been described here as needing more than 95s and staying unmeasured by design. The
measurement pass does keep failing to bring it back inside its limit - it did not return in 80s on
tree-e5da2cf5fe53, nor in 88s on tree-a79906dbeea8. But on both of those keys the file then ran WHOLE inside
a shard and passed:

- tree-a79906dbeea8 (74b2179): 15 passed, 77.1s, whole file, one shard.
- tree-56b2956d9831 (5279118): 15 passed, 74.4s, whole file, one shard.

So the record has two different facts in it and they were being read as one. A measurement timeout says the
measurement phase did not get the file back inside the limit it could give it; it does not say the file is
too big to run. The file fits a 108s window with room to spare and passes whole. What is unmeasured is the
number the planner would like, not the file's result - and the planner copes: a file with no measurement is
attempted (its own shard, split by test id if it times out), which is how both of those runs happened.

The handover line should read: test_screens.py has repeatedly failed to MEASURE inside the cap (80s, 88s),
and has twice run whole and passed inside a shard (77.1s, 74.4s, 15 tests). It is not "unmeasured by design";
it is a file whose measurement is unreliable and whose shard run is reliable.

Re-measured on 2026-12-13 04:03 in a window of its own (`--measure-only --remeasure tests/browser/
test_screens.py`, window 108, limit 95s): 77.8s, 15 passed, 0 failed. So the file does return inside the cap
when the window has room for it - the earlier failures were attempts given 45s, 80s and 88s, which is the
same rule this runner learned twice today: a step may not outlive its window, and an attempt given less than
the file needs is not evidence about the file. It still sits close enough to the cap that an 88s attempt
sometimes loses, so a shard of its own is the honest arrangement; what is wrong is only the word
"unmeasurable".

### The extra splitting is a cost, not lost coverage

The grant rule (a shard is given what the window has left, not the cap) makes a part of a split file inherit
a smaller grant when it runs later in a window, so it can split again. Observed on tree-56b2956d9831:
test_switch_offer.py went whole -> 2 parts -> one part -> 2 parts across three windows before every part was
green. Nothing was lost: every part recorded its own result, the coverage accounting still found every file
inside a recorded shard, and the gate closed with 132 tests counted. The cost is windows, not coverage. If it
starts costing more than it saves, the shape is that a part's grant should be its own measured part time
rather than what is left in the window - a runner change of its own, red first, not a patch mid-gate.

### The two runner rules this gate paid for

- A shard is DEFERRED when the window cannot hold it: `window_gives_shard` (c22068e) computes the allowance
  from what is left less the cleanup, and a deferred shard records nothing, so the run ends "NOT a full pass"
  with rc=2 rather than counting a deferral as a pass (proved in tests/test_units_shard_deferral.py: the
  deferred shard is not recorded, is not split, and runs in a fresh window).
- A shard is GIVEN the window, not the cap: `ensure()` computes its grant when the shard starts (5279118), so
  a shard that overruns times out inside the window, is recorded "did not fit ... split", and the summary
  always prints (red proof: tests/test_units_shard_window_timeout.py - "was given 44s in a 60s window that can
  hold 38s").

Two holes the live gate found in the first rule and fixed in 74b2179: a shard that was already green was
being deferred from the top of every window ("4 of 8 green", 95ms, nothing run, forever), and a shard too big
for any window was deferred forever instead of running so its own timeout could split it.

## 2026-12-13 - the project screen offered a video the disk no longer had

What the screen said (frame `/downloads/look_en_project_360.png`, taken at 360 on the real app): a project
whose video file had been deleted showed, under the heading "Video", the line "Saved in this project" with
"Play" and "Open folder" beneath it.

What was true: the video file had been deleted. Play had nothing to play and the pack had nothing to watch.
The same screen also carried a resume card saying "This project stopped before its video", and the projects
list already showed the row as "Voice" - so the screen held the truth and a claim contradicting it at once,
because the video block read the stored path as if a stored path were a file.

Fixed: the video block is shown only when the path exists on disk. A pack whose video is gone gets no
"Saved in this project", no Play and no Open folder; the resume card above already says what happened and
what Continue does. A pack with a real video keeps the row unchanged.

Red proof: `tests/browser/test_video_row_truth.py` - the deleted-video case failed on the old screen
("the screen offers a video the disk does not have") and the real-video guard passed then and still passes.

## 2026-12-13 - the edit screen's button row was wider than the page, and clipped in Arabic

Measured at 360 on the real app. The row holds Re-render, Save and Add scene.

What the screen said (frames /downloads/look4_en_edit_360.png and /downloads/look4_ar_edit_360.png): in
English the row ran to x=354 - past the 336 the page's 24px padding leaves, but still inside the window. In
Arabic the same three controls are laid out from the right, and the leading Re-render pill's painted fill ran
from x=248 to the last column of a 360-wide window: its rounded cap and icon were cut off by the edge.

What was true: the row did not fit the content box in either language. The semantics box reported 245..336,
inside the content box, so a check that trusted the layout tree passed while the screen showed a clipped
button.

Fixed: `ft.Row([btn, save_btn, add_btn], spacing=8, wrap=True)`. Both languages now wrap instead of drawing
outside the page - English shows Re-render and Save on the first line with Add scene under them, Arabic shows
the pill and Save, then Add scene. That is a visible change to the English screen too, and it is the honest
one: the row was 18px too wide there as well.

Red proof: `tests/browser/test_edit_row_fits.py`, parametrised over both languages, reads the frame rather
than the layout tree - nothing may be painted in the last three columns of the row's own band. It failed on
Arabic before the change and passes on both after.

## 2026-12-13 - the row's overflow button: a 40px target with no name, and a test that passed for free

Measured at 360x800 on the real app, both languages. The projects row is a ListTile with a trailing
PopupMenuButton.

What the screen said: the button's box was 40x40, sitting 24px short of the row's own edge, so a press in
that strip opened the project instead of the menu. Its semantics node had no label, and the row's node read
"More, Healthy pack, Video ready" - the button's tooltip had merged upward into the row.

What was true: a thumb near the trailing edge landed on a different action, and a screen reader could not
name the menu button at all.

Fixed: the button is 48x48 and the row's content padding gives up the trailing side (the leading side in
Arabic) so the button's box reaches the row's edge; the row stays 64px tall. The button now carries its own
name, "More" / "المزيد", and the row's label no longer starts with it.

Red proof: `tests/browser/test_row_menu_target.py`, parametrised over both languages - the button measures at
least 48x48, a press at the row's trailing edge opens the menu and does not open the project, and the button
answers to the row's own word. All three failed before the change (40x40, unnamed, and the trailing press
opened the project at x=334 in English and x=26 in Arabic).

Two mechanisms worth knowing before adding a control to a row:

- A tooltip becomes the accessible name only when the icon is passed as `content=ft.Icon(...)`. With
  `icon=ft.Icons.X`, the tooltip merges up into the row's node instead, so the row reads with the button's
  word in front of it and the button itself stays unnamed. That single difference is what both the missing
  name and the false green below came from.
- The same merge runs the other way when a Semantics label and a tooltip are both on one control: the
  unreadable row's delete button read "Delete\nDelete" until the tooltip was dropped. A row action gets its
  name from exactly one place - the tooltip when the icon is passed as content, a Semantics container when
  the control has no menu under it - never both.
- A test that clicks a control by a word can click the row instead. `test_open_failed.py` used to click
  "More"/"المزيد", which matched the row's label, so it opened the project and then used that screen's own
  "Open folder" button: it was green while never touching the row menu. It now opens the row menu through
  the button and picks the item from the popup.

The same shape existed in a second place, and both are closed in this change. The unreadable-project row's
delete button had it too: its tooltip merged into the row, which read "Delete, Unreadable project,
half-written.json", and the button itself was an unnamed 40x40 box. It is now a named 48x48 target that
reaches the row's edge, held by `test_the_unreadable_row_delete_button_is_a_48px_named_target` in the same
file, parametrised over both languages. On that row a near miss opens nothing, because the row has no
on_click, so the harm there was the unnamed control and the small target on a destructive action.

CORRECTION, 2026-12-14: the note that used to sit here called the page's root node a polluted TITLE and left
it as a known leftover. It is not a title. The nodes that read "GexoCreatorMore" are the page's aggregate
semantics containers: their label is every text on the screen concatenated in order - measured on the
projects list, the same node reads "GexoCreatorSecond packThis project stopped before its video...", the whole
screen. A screen reader reads the focused node, not that container, so nothing announces "GexoCreatorMore",
and there was never a claim to fix. Reading a label off the root node and calling it a title is the mistake;
the fix is the reading, not the widget.

## 2026-12-13 - the known-reds list is a control, not a record: a stale entry now fails the gate

`tests/known_reds.json` is the named list behind the browser gate's "every one of them a registered known
red, not a pass". It already refused a red that was not on it, a list that had grown, and an entry past its
expiry. What it did not do was notice an entry that had STOPPED failing: a red gets fixed, stays on the list,
and the next time that test breaks the gate waves it through - a licence to break it again.

Now both verdicts ask the question. A green pass with a registration that did not fail is refused, and so is
a pass carrying a registered red when another registration did not fail. The check is scoped to the suite
being run, because the one file covers both: without that, the units gate would call every browser entry
stale and the browser gate would call every unit entry stale, and both would fail on a correct list.

The message names the entry and says what to do: remove it from `tests/known_reds.json` in the same commit
that fixes it, so the diff shows the list shrinking when a defect is cured.

Held by `tests/test_known_reds.py`: a registration that no longer fails is reported, one that still fails is
not, the check ignores the other suite's entries, and the gate asks the question in both of its verdicts
rather than only in the branch that happens to be taken.

## 2026-12-16 - every write path in the app, counted, and which of them are guarded

*Read this section as history. It was written from 00:50 on 2026-12-16 and each paragraph below carries the day
it was true. The current count and the current table are generated from the source by
`python3 tools/write_census.py --write-doc` and live in the census block further down; the guards named here are
still the ones that run, and the counts are not.*

Parent, 2026-12-16 00:50: "count every write path in the app - not just the project edits - and produce the
three things: the count, the list with what each one writes and whether it is guarded, and a guard that counts
the population from the code so a new write site cannot arrive unguarded."

**The count, generated (2026-12-16 night): 70 write sites in 15 files, 25 with a local try, 1 inside a
`finally`, and exactly one destructive site that relies on its caller** - `server/host.py`'s `os.replace` of the
job store, whose reporter has a test asserting the host's whole sentence. The rest need no local try for a
reason, not by luck: `os.makedirs` is create-only (a wrong create costs a folder), the atomic writers raise by
design and every caller reports, `json.dump` runs inside `atomic.staging`, the `wave.open`/`open` sites are the
renderer's and voice cache's own temp files, and the cover and project `.save` calls go through
`atomic.staging` too.

The table below is generated by `python3 tools/write_census.py --write-doc` between the markers, and
`tests/test_the_write_table_matches_the_census.py` fails when the block in this file is not what the census
prints - a generated table that nothing checks drifts exactly like a hand-written one, just more quietly. At
00:50 that morning the same table was hand-written and said 39 sites in 12 files with 6 guarded; both numbers
were true then and neither is now.

<!-- census:start -->
72 write sites in 15 files, 26 with a local try, 1 inside a `finally`.

| file | sites | local try | in a finally | what it writes |
|---|---|---|---|---|
| gexocreator/core/pipeline.py | 15 | 4 | 0 | `atomic.copy`, `os.makedirs`, `os.remove`, `os.replace`, `save`, `wave.open` |
| gexocreator/ui/app.py | 9 | 8 | 0 | `Image.open`, `d.save`, `im.save`, `os.makedirs`, `os.remove` |
| gexocreator/core/atomic.py | 8 | 3 | 0 | `json.dump`, `open`, `os.makedirs`, `os.open`, `os.remove`, `os.replace` |
| gexocreator/publish/export.py | 8 | 1 | 0 | `atomic.copy`, `atomic.write_json`, `atomic.write_text`, `os.makedirs`, `os.remove` |
| gexocreator/core/config.py | 6 | 3 | 0 | `atomic.write_json`, `atomic.write_text`, `open`, `os.makedirs`, `os.remove`, `os.replace` |
| gexocreator/video/render.py | 5 | 3 | 1 | `Image.open`, `os.remove`, `wave.open` |
| gexocreator/server/host.py | 4 | 0 | 0 | `json.dump`, `open`, `os.makedirs`, `os.replace` |
| gexocreator/video/cover.py | 4 | 0 | 0 | `os.makedirs`, `save` |
| gexocreator/core/errors.py | 2 | 2 | 0 | `open`, `os.replace` |
| gexocreator/core/gemini.py | 2 | 0 | 0 | `wave.open` |
| gexocreator/core/naming.py | 2 | 1 | 0 | `os.remove`, `p.save` |
| gexocreator/core/project.py | 2 | 0 | 0 | `atomic.write_json`, `os.makedirs` |
| gexocreator/publish/scheduler.py | 2 | 1 | 0 | `atomic.write_json`, `os.replace` |
| gexocreator/server/client.py | 2 | 0 | 0 | `atomic.write_bytes` |
| gexocreator/__main__.py | 1 | 0 | 0 | `os.makedirs` |
<!-- census:end -->

**The rule the guard enforces**: the two surfaces with nobody above them - a Flet click handler and the
background ticker - must guard every write locally. Everywhere else an exception has a caller that reports it,
which is why those files are not held to a local try. The guard reads the source with ast, counts the sites,
and fails on a new unguarded one in either surface; two entries are allowlisted with their reason (the queue's
own writer and duplicate_project), because their callers do the catching.

**The finally rule, added 2026-12-16 evening** (parent, same day): a write inside a `finally` must guard
locally, whatever surface it is in and whoever calls it, because its exception does not travel up to a reporter
- it replaces a success. The existing rule above is about who reports a failure; this one is about a failure that
never gets reported because it swallowed the answer instead. `render_video` was the instance: a temp wav that
would not delete raised out of the cleanup and turned a finished video into "the render failed". The census now
prints an `in_finally` column for the same reason - a class that is only remembered is a class that is missed.

**The census's primitive set is enumerated, not remembered** (`tools/write_census.py`, `PRIMITIVES`): each key
carries why it is a write - the app's own atomic writers, `json.dump`, the `os` renames/removes/makedirs,
`shutil`'s copies and moves, `pathlib`'s write_text/write_bytes, any object's `.save` (that is how
`duplicate_project`'s project file is written, and the first hand list missed it), and `open` only when its mode
truncates or creates. The census also prints every call whose name looks like a write and is not in that set,
as UNCLASSIFIED CANDIDATES, so a door it cannot see is visible as a door: 38 candidates on this tree, each one
checked by hand and none of them a filesystem write (Flet `overlay.remove`, `str.replace`, `list.copy`, a pipe's
`stdin.write`).

**Counted again from the source, 2026-12-16 evening** (`python3 tools/write_census.py`): **66 write sites in 15
files, 20 with a local try, 1 of them inside a `finally` (guarded)**. The table above says 39 and 6, and the two
numbers are not in disagreement once you know what each counts: with the nine primitives the table used, the census
gives 38 sites in 12 files (39 counting `duplicate_project`'s `.save`, which the table counted by hand and the first
hand list missed), and the table's "6 guarded" was true at 00:50 that morning - six more guards landed during the
day. The 64 comes from the widened set: `.save`, `pathlib`'s writers and truncating `open` add 26 sites in three
files the old set never looked at. One site, one day, and one set: the count is a function of its primitive list,
which is why the list is now enumerated in the script and printed with the count. The census script exists because
the table was already stale by the end of the day it was written - a hand count of a population that changes is a
record, not a check.

**A post that may have landed, 2026-12-17**: `manager.publish` caught every exception from the platform
publisher and treated it as a refusal - it exported a pack and returned "exported", so the row told the person to
post it by hand, and a post that was already public got posted a second time. The scheduler's own catch-all wrote
"failed", which invites the same second post. The distinction that matters is now typed, not textual: `publish/http.py`
raises `PlatformRefused(HttpError)` for a request the platform answered and refused - `AuthError` for 401 and 403,
and Telegram's own `ok: false` - and only that means "nothing was posted, export a pack". Any other exception from
the publisher returns `uncertain` with the pack still made, and the row says "a scheduled post may or may not have
gone out - the app could not record the result, so check the account", a sentence that does not imply the post
exists. Two older tests changed with the contract, deliberately: a 500 used to read "exported" (which invited a
second post) and now reads "uncertain", and the 401 test raises the typed error the transport actually raises. `tests/test_a_post_that_may_have_landed_is_not_reported_as_failed.py` holds both directions: the
non-auth raise reads uncertain (red on the old code, which returned "exported"), and a typed 401 still exports a
pack and marks the link rejected.

**The census's blind spot, closed 2026-12-17**: the census prints every call whose name looks like a write and
is not in its primitive list, and those candidates were checked by hand once and then forgotten. They are now
written down in `tests/census_unclassified.json` with a reason each that says what the call actually does - a PIL
layer copy, `str.replace` on a caption, a Flet control taken out of the overlay, a frame written to ffmpeg's
stdin, the HTTP response body - and `tests/test_a_new_write_shaped_call_is_seen_by_the_census.py` fails when a new
one appears, names it, and asks for a reason rather than a shrug. It fails only for a write-shaped name: adding
an ordinary helper to the same file leaves it green, measured, so the gate does not become a nuisance that people
update blindly. A second test fails on a reason whose call is gone, so the list cannot fill with beliefs.

**The create-only sites, checked 2026-12-17**: all twelve `os.makedirs` calls in the app pass `exist_ok=True`,
so none of them can lose work and none fails on a folder the person already had. The one shape that could fail a
run for nothing - `os.makedirs(path)` without it, which raises `FileExistsError` the second time - is now read
from the source by `tests/test_every_makedirs_tolerates_an_existing_folder.py`, with a second test holding that
the scan finds the calls at all (a scan that finds nothing passes the first test while checking nothing). Proven
red by removing `exist_ok=True` from the CLI's own call.

**The files the hand table never looked at, checked 2026-12-17**: `core/gemini.py` and `server/client.py` hold
four writes between them - two `wave.open` calls in the voice writer and two `atomic.write_bytes` calls that save
the host's video and its project. The question was not what they write but whether anyone is told when they
fail. The voice writer's failures reach the pipeline's caller (the app shows `friendly(ex)`, the host records the
job as failed); `render_remote`'s do the same, and that is now held by
`tests/test_a_remote_video_we_cannot_write_says_so.py`, which makes the host call fail the way a full disk fails
it and asserts the screen's sentence - "Could not write to the project folder. Check free space and permissions,
then press Retry." - rather than that something was caught. Proven by replacing the app's `friendly` with a
generic sentence: the test goes red with "Something went wrong" on the screen.

**The population, closed 2026-12-16 night** (`python3 tools/write_census.py`): 70 write sites in 15 files, 25
with a local try, 1 inside a `finally` (guarded). Of the 45 without a local try, by primitive: `os.makedirs` 11
(create-only - a wrong create costs a folder, not a library), the atomic writers 9 (`atomic.write_json` 4,
`write_text` 3, `write_bytes` 2 - they raise by design and every caller in the table reports), `atomic.copy` 4
(overwrites, raises to a reporting caller), `json.dump` 2 (inside `atomic.staging`), `wave.open` 5 and `open` 4
(the renderer's and the voice cache's own temp files), `PIL .save` 7 and the project `.save`/`p.save`/`d.save`
(the project file and the cover, both through `atomic.staging`). **One destructive site remains without a local
try: `server/host.py`'s `os.replace` of the job store, and it is the one whose reporter now has a test.**
So the table's rule holds site by site, and the files the old table never looked at (`core/gemini.py`,
`server/client.py`, `core/errors.py`) hold no writes that can lose work.

**The two destructive sites now have reporters with tests behind them, 2026-12-16 late**: the table's claim
"a caller reports it" was true and unchecked. `server/host.py`'s job-store write is covered by
`tests/test_a_job_the_host_cannot_record_is_refused_not_dropped.py`, whose assertion is now the host's whole
sentence - "the host could not record the job: No space left on device" - instead of the substring "could not",
so dropping the reason fails it. `core/pipeline.py`'s move of the finished part onto the video's name had no
reporter test at all: `tests/test_a_video_that_cannot_be_moved_into_place_tells_the_person_why.py` refuses the
move on the real path and asserts the sentence the screen shows (`friendly(ex)`'s "Could not write to the
project folder..."). Both were proven to fail by removing the thing they guard - swallowing the move fails
both, dropping the cleanup fails the second.

**Found while writing those tests**: a refused move left the part file behind. The part is a full-length video,
and `sweep_parts` only removes parts whose writer is gone - so on a full disk, the space the person needs to
fix the problem stayed held by a file nothing would touch until the app restarted. A failed move now removes
its part before raising.

**Found by the census, fixed here**: `_cover` swallowed a failed cover render on purpose - a cover must not
cost the person their video - but the cover's name is built from the video's path, so a re-rendered video whose
cover failed kept the PREVIOUS render's cover exactly where the pack looks for it, and `export_pack` copies any
cover that exists. The post went out with another video's words on its thumbnail, and nothing on screen said the
cover was old. A missing cover is reported by the pack in words; a wrong one is not seen at all. A failed cover
render now leaves no cover. `tests/test_a_cover_that_cannot_be_made_does_not_keep_the_last_one.py` fails on both
counts before the fix - the stale file is still there, and the pack ships it.

**Found by the census, fixed here**: `config.load_settings` only caught FileNotFoundError, so a settings.json
that is truncated, hand-edited or half-synced raised `JSONDecodeError` out of `app.main`'s first line and the
window never opened - no message, and the project list on disk unreachable until the person found a hidden file in
`~/.gexocreator` and deleted it. Settings are regenerable and the projects are not: an unreadable settings file is
now set aside as `settings.json.bad` (kept, not thrown away) and the app opens with defaults.
`tests/test_a_broken_settings_file_does_not_keep_the_app_closed.py` drives the real `app.main` with a truncated
file and fails on it before the fix, with a second test holding that a readable file is still obeyed. Opening with
defaults in silence is a second unexplained failure on top of the first, so the app says it once - one line under
the title, in the app's language, naming `settings.json.bad` - and a marker file consumed by that start keeps it
from coming back on the next launch; two more tests hold the line's presence and its absence on the next boot.

**Found by the census, fixed here**: a pack re-exported for a platform whose project has no video kept the
previous export's `video.mp4` and `cover.png` in the same folder next to the new caption and spec - a pack that
reads as one project and would post another's video, and one the older missing-video check could not see because
a `video.mp4` *was* there. The folder is now cleared of files this export did not write, and if one cannot be
removed (read-only folder, a program holding it) the spec says so instead of handing over the chimera.
`tests/test_a_reexport_does_not_mix_todays_caption_with_yesterdays_video.py` fails on both counts before the fix.

**Found by the census, fixed here**: `render_video` deleted its temp wav inside a `finally`, and an `os.remove`
that failed there (another program holding the file on Windows, a read-only folder) raised out of the cleanup and
replaced a successful return. The video was encoded and on disk; the app reported the render as failed and the
person lost the result. `tests/test_a_temp_file_that_will_not_go_does_not_lose_the_video.py` fails on that input
today - it raises `PermissionError` instead of returning the path - and the cleanup now swallows an `OSError`.

**Found by the sweep, fixed here**: run_due saved the queue only at the end of the run. A failed save left the
file saying "pending" after a post had gone out, and the next tick - sixty seconds later - published the same
item again: a duplicate under his name. The queue now writes "posting" to disk *before* the publisher is called,
so a result that cannot be written leaves "posting" behind; the next tick turns that row into "uncertain" and
says "a scheduled post may or may not have gone out - the app could not record the result, so check the account"
instead of posting it again. The row stays on the screen, because the answer to it is on the account, not in
the app.
