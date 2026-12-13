# THE DUA HOUR: complete migration guide

This folder holds the whole channel: every rule the owner gave, every style decision, the full video engine,
all assets (nature clips, nature sounds, fonts, OpenDua texts and recitations), and the planning state.
Give this file to Claude in the new account first. Then RUNBOOK.md is the step-by-step for each run.

Handover: Publer (old account) posts everything up to and including **17 Dec 2026**.
The new account with **Buffer** takes over from **18 Dec 2026**, **2 posts a day, every day, no end date**.
Zapier and Publer are no longer used in the new account.

---

## 1. What the channel is
- Name: **THE DUA HOUR**. Islamic dua videos from **Hisn al-Muslim** (Fortress of the Muslim, Sa'id bin Ali bin Wahf Al-Qahtani).
- Platforms: Instagram, TikTok, YouTube (channel "The Dua Hour", id UCPPR1ZnA7ti4-FvC1QItjlg).
- Contact email: **tdh@reclaivo.com**.
- Sister channel: The Quran Sounds (same owner). **Never touch The Quran Sounds' files, branches or posts.**

## 2. The owner's rules (non-negotiable)
1. **Accuracy first.** These are duas from the Quran and Sunnah. If anything on screen, in the audio or in a caption
   might be wrong (wrong text for the title, cut-off text, wrong reference, mismatched audio), do NOT post it.
   Skip it and report it. Duas already found with OpenDua source-text errors are blocked in state.json
   (planner.blocked_entries) and must stay excluded.
2. **Portrait (9:16) videos are ONE dua only.** Never merge duas in a portrait video until the owner says so.
3. **Landscape (16:9) only for videos over 5 minutes.** Shorts and mids are portrait only.
   Merging is only allowed in the weekly 16:9 long video, and only ONE category per long video.
4. **Formats**
   - Short: one dua, about 8 to 27 s, portrait, Instagram + TikTok + YouTube.
   - Mid (evening): one longer dua, about 28 to 90 s, portrait, Instagram + TikTok + YouTube.
   - Long: about 10 minutes, landscape, one category, every Sunday evening, YouTube only, every dua listed
     with a timestamp in the description.
   - Every 4 weeks: a 1-hour video (that month's Shorts plus more duas, grouped by category, not mixed).
     It is over 100 MB, so render it and tell the owner (it is not auto-posted).
5. **Schedule (Buffer, from 18 Dec 2026, permanent):** 2 posts a day, UK time:
   - 08:00 Short
   - 19:00 Mid (on Sunday 19:00 the Long video instead)
   (History: Publer trial was 2 a day to 8 Dec, then 1 a day at 19:00 from 9 to 17 Dec.)
6. **When the duas run out, start again from dua 1** in book order, with a DIFFERENT background clip than last time
   (state.json `clips_used`). The planner does this automatically (`cycle`).
7. **Captions**
   - No emojis. No em dashes or en dashes. Maximum 5 hashtags.
   - First line = the YouTube title, max 95 characters. Every title unique.
   - ALWAYS include exactly: `If you notice any mistake or issue in this video, please contact us at tdh@reclaivo.com`
   - Never write "JazakAllah" and never "so we can correct it".
   - Credits in every caption:
     `Recitation: Muhammad Jumah for OpenDua`
     `Arabic, transliteration and translation: OpenDua (opendua.org), CC BY 4.0`
     `Source: Hisn al-Muslim (Fortress of the Muslim) by Sa'id bin Ali bin Wahf Al-Qahtani`
   - Short title format: `{Dua name} | Hisn al-Muslim {number}`.
   - planner.check() enforces all of this. Never bypass it.
8. **Failed posts:** if a post fails on one platform only (scheduler glitch), repost it on THAT platform only.
   Before reposting, check the full first line against posts already live on that account, so nothing is posted twice.
   After recovery, delete the failed post so no later run reposts it again.
9. **Runs:** the automation runs **twice a week (Tuesday and Saturday)** only, to save credits. Never daily.
10. Only the owner's accounts and connectors for this channel may be used.

## 3. Video style (exact)
- Background: a nature clip (assets/nature, 32 clips) darkened: `colorchannelmixer=rr=0.27:gg=0.27:bb=0.27,eq=saturation=0.8,vignette=PI/4`.
  A dua that repeats gets a different clip from last time.
- Text, top to bottom, centred:
  - Arabic in **Amiri Quran** (assets/fonts/AmiriQuran-Regular.ttf), rendered with PIL + raqm (right-to-left shaping).
  - Transliteration: small, italic (FreeSerif Italic).
  - English translation: bold serif (FreeSerif Bold), followed by `(Hisn al-Muslim N)`.
  - Bottom: `RECITED BY MUHAMMAD JUMAH` and `THE DUA HOUR`.
- Portrait layout: 1080x1920. Text block centred on the screen (x 540, y 960), inside y 480 to 1440, text width 740,
  about 170 px clear on each side (TikTok and Instagram buttons). Never push the text towards the top.
- Landscape: 1920x1080 (long videos only).
- **Frame 0 is the thumbnail** (big title card): the thumbnail overlay shows for t < 0.1 s, the first page starts at 0.1 s.
  **No fade-in** (it makes the thumbnail black). **Fade-out at the end.**
- Long text is split across pages in sync with the recitation segments.
- Audio:
  - Recitation by Muhammad Jumah (OpenDua audio), with **strong echo**:
    `aecho=0.8:0.9:110|220|330|440|550:0.45|0.33|0.23|0.15|0.09` (video2.ECHO = "strong", owner approved).
  - Under it, very quiet nature sound throughout: 1 or 2 at random from rain, stream, birds, wind (assets/sfx). NEVER use the fire sound (owner: it sparks); it is deleted.
  - loudnorm on the mix.
- Encoding: libx264 veryfast, CRF 21 (long CRF 23), yuv420p, 30 fps. maxrate 1250k for videos over 300 s, else 5M.

## 4. The engine (engine/)
- `build.py`: paths, fonts, page and thumbnail rendering (render_page, render_thumb), background filter, segments.
- `video2.py`: make_part / make_video (clip choice avoiding used clips, thumbnail at frame 0, echo, sfx mix, fade-out).
- `names.py`: display names for every dua number.
- `planner.py`: names/titles, captions (meta_short, meta_mid, meta_long), hashtags, clean() (removes dashes),
  check() (caption rules), blocked entries, picking (pick_short, pick_mid, pick_long), LONG_PLAN (12 long-video
  categories in order), cycles (random in cycle 1, book order from cycle 2).
- `week.py`: `plan <week> <start date>` and `render <week> [ids]`. slots_for() holds the schedule
  (BUFFER_START = 18 Dec 2026, 2 a day).
- `publish.py`: hosts the finished files and writes `posts.json` (platforms, UTC time, YouTube title, caption, public URL).
- `state.json`: everything already planned/posted, used duas, used clips, cycles, blocked entries, recovered posts.
  Prepared for the handover: nothing unposted after 17 Dec is left in it. The next plan is **week 6 starting 2026-12-18**.
- `pending.json`: posts rendered but not yet scheduled (empty now).
- `setup.sh`: links everything into /home/claude/dua_videos and /home/claude/opendua (the paths the code expects).

Requirements: Python 3 with Pillow built with raqm (`from PIL import features; features.check('raqm')` must be True),
ffmpeg 6+. Network access for git push and the scheduler.

## 5. Media hosting (Buffer needs a public URL per video)
IMPORTANT: the new account uses a DIFFERENT GitHub account. Nothing from the old GitHub account (motivationreclaimed)
is needed or used. Set REPO in engine/publish.py to the new account's own repo (publish.py refuses to run until you do).
The old setup, for reference only, used the repo `motivationreclaimed/tqs`:
- Files under 19 MB: orphan branch `tdh-media` (force-pushed each batch), URL via jsDelivr pinned to the commit SHA:
  `https://cdn.jsdelivr.net/gh/motivationreclaimed/tqs@<sha>/<file>`.
- Bigger files (long videos): GitHub Pages folder `tdh/` on the shared gh-pages branch:
  `https://motivationreclaimed.github.io/tqs/tdh/<file>`. The Quran Sounds run force-pushes gh-pages, so hand the
  URL to Buffer immediately after publishing; Pages needs about 90 s to deploy.
- raw.githubusercontent.com URLs do not work with schedulers. Google Drive uploads over 4.2 MB failed. 
- If the new account uses a different GitHub repo, change `REPO` in publish.py (and the clone URL in RUNBOOK.md).
  The new account must have push access to whichever repo is used.

## 6. Buffer
- Connect Instagram, TikTok and YouTube (The Dua Hour) in Buffer, then connect Buffer to Claude in the new account
  (Buffer connector, or Buffer API key).
- Each post: the video URL from posts.json, the caption (`text`), and for YouTube the title (`yt_title`, the first line).
  Shorts and mids go to all three channels; the long video goes to YouTube only.
- Times in posts.json: `when` is UTC, `when_uk` is the UK clock time (08:00 / 19:00). Use the time zone Buffer expects.
- If Buffer's plan limits how many posts can be queued per channel, the twice-weekly run tops the queue up to the limit.
- Never create a post twice: after any timeout, list the queue before retrying.

## 7. Weekly long video categories (LONG_PLAN, in order, repeating)
1 Duas Before Sleeping; 2 Dhikr After Salah; 3 Morning & Evening Adhkar (Part 1); 4 (Part 2 removed: under 5 minutes);
5 Duas for Anxiety, Worry and Hardship; 6 Duas for Protection; 7 Duas of Salah; 8 Duas for Travel;
9 Daily Life Duas from Waking Up to Leaving Home; 10 Duas for Sickness, Death and the Grave;
11 Duas for Food, Fasting, Rain and Nature; 12 Duas for Family, Manners and Everyday Situations.
Posted: 1 (29 Nov) and 3 (11 Dec). Number 2 was never posted as a long video. The next long video is "Duas for Anxiety, Worry and Hardship".

## 8. Sources and credits
OpenDua (opendua.org), CC BY 4.0: Arabic, transliteration, translation (assets/opendua/catalogue.json, 267 entries,
about 230 with recordings) and the recitations by Muhammad Jumah (assets/opendua/audio).
Nature clips and sounds: Pexels / Pixabay, downloaded by the owner.

## 9. What is in this package
- `engine/`, `state.json`, `pending.json`, `setup.sh`: ready to run.
- `assets/nature/`: 32 background clips (compressed for the engine).
- `assets/sfx/`: rain, stream, birds, wind (m4a loops; fire removed for good).
- `assets/fonts/`: Amiri Quran + FreeSerif family.
- `assets/opendua/`: catalogue.json and every recitation.
- `originals/`: the owner's original uploads (sound mp3s, Amiri font, OpenDua catalogue and audio zip,
  Morning and Evening Adhkar zip, reference screenshots).
- `PASTE_THIS_PROMPT.txt`: the one prompt to paste in the new account (with this zip attached) to set everything up.

Note: the background clips in assets/nature were re-encoded smaller so the whole package fits in one file
(they are shown at 27% brightness, so there is no visible difference). The owner's full-size original nature
videos stay in the old account's chat uploads and are not needed by the engine.
- `RUNBOOK.md`: the steps for each twice-weekly run with Buffer.
- `SCHEDULED_TASK_PROMPT.txt`: paste this as the scheduled task in the new account.
- `docs/OLD_RUNBOOK_PUBLER.md`: the old Publer/Zapier runbook, for reference only.

## Posting rate change (13 Dec 2026, owner's instruction)
From 23 Dec 2026 the channel posts ONCE a day at 19:00 UK (see ONCE_FROM in engine/week.py). Posts already scheduled for 18 to 22 Dec stay at 2 a day. With Buffer's 10-per-channel limit, one a day makes the queue last about 10 days instead of 5.
