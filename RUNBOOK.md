# The Dua Hour: twice-weekly run with Buffer (Tuesday and Saturday). Follow exactly.

Read MIGRATION_GUIDE.md once for the full rules. Short version of the rules that matter in every run:
accuracy first (skip anything that may be wrong), portrait = one dua only, 16:9 only for the long video (over 5 min),
2 posts a day until 22 Dec 2026 (08:00 Short, 19:00 Mid), then ONE post a day from 23 Dec 2026 at 19:00 (Mon Short, Tue Mid, Wed Short, Thu Mid, Fri Short, Sat Mid, Sunday Long). Sunday 19:00 is always the Long. Captions with no emojis, no dashes, max 5 hashtags,
title on line 1 (max 95 chars, unique), the tdh@reclaivo.com line always, no "JazakAllah". Never touch The Quran Sounds.

## 0. Setup
1. Get the engine: `git clone --depth 1 -b tdh-engine https://github.com/reclaivo/tdh /home/claude/tdh_engine`
2. `bash /home/claude/tdh_engine/setup.sh` (links everything into /home/claude/dua_videos and /home/claude/opendua).
3. Check Buffer is connected and shows the Instagram, TikTok and YouTube channels of The Dua Hour. If not: STOP, post nothing, report.

## 1. Failed-post recovery (FIRST, every run)
1. List posts in Buffer that failed or errored.
2. For each: check the account for a post already live with the exact same first line. If one exists, do not repost;
   just remove the failed post.
3. Otherwise repost it to THAT channel only, same video and same caption, publish now. One retry only.
4. Remove the failed post after recovery so no later run reposts it. Report every recovered post.

## 2. Top-up
1. Count queued posts per channel in Buffer.
2. Work through pending.json first, then planned videos in state.json (by `when`) without `"scheduled": true`.
   For each slot whose time is in the future and whose channels have room in the queue:
   a. Render if needed: `cd /home/claude/dua_videos && python3 week.py render <N> <ids>`
      (about 2 to 3 minutes per short; run in chunks under 10 minutes).
   b. Visual check: grab frame 0 and a middle frame (`ffmpeg -ss T -i file -frames:v 1 x.png`) and look at them.
      Frame 0 must be the thumbnail; text centred, nothing cut off, Arabic correct for the title.
   c. `python3 publish.py <ids>` -> posts.json with url, text, yt_title, platforms, when (UTC), when_uk.
   d. Create the Buffer post(s): video url, caption text, YouTube title = yt_title, scheduled at `when`,
      to the channels in `platforms`. List the queue to confirm. Never duplicate; after a timeout, list before retrying.
   e. Set `"scheduled": true` on that video in state.json (remove it from pending.json if it was there).
   If a slot's time has already passed, mark it `"skipped": "time passed"`.
3. If fewer than 14 unscheduled planned videos remain, plan the next week:
   `python3 week.py plan <N> <first day>`, N = highest `wN_` in state.json + 1, first day = day after the last planned `when`.
   (First Buffer plan: `python3 week.py plan 6 2026-12-18`.)
4. Every 4 weeks: render the 1-hour video and tell the owner (too big to auto-post).
5. Save state.json and pending.json back to wherever the owner keeps the engine (commit and push if it is a git repo).
6. Report in 3 lines: what was scheduled, what is next, any problem.

## Buffer limits (learned 11 Dec 2026)
- BufferTDH allows 10 scheduled posts PER CHANNEL. The weekly long video counts only against YouTube, so YouTube fills first. Schedule a video on all three channels or on none: if YouTube refuses, do not leave it on TikTok and Instagram only.
- Long video (over 100 MB is refused): upload with upload_asset using `file` name and size, then PUT the file with curl to the returned URL. Post it on YouTube with type regularVideo. No GitHub Pages needed.
- When the duas run out, start again from dua 1 with a different background clip (MIGRATION_GUIDE section 1 rule 6).

## GitHub does the daily top-up (14 Dec 2026)
- `.github/workflows/tdh-topup.yml` runs `engine/ci_topup.py` every day at 06:17 UTC with the repo secret BUFFER_API_KEY. It renders, checks, uploads straight to Buffer and schedules the next planned videos until Buffer has no room, marks them in state.json and writes `reports/last_run.md`.
- Claude runs are the BACKUP: read `reports/last_run.md` first. If the queue is more than 3 days long and the report shows no problems, stop. Otherwise do the normal job below. Claude is also the one who recovers failed posts and re-times slots that ended up in the past (the GitHub job reports those and fails, it never guesses).
- Never schedule by hand a video that the report says is already scheduled: list the queue first.

## Weekly Claude, daily GitHub (18 Dec 2026)
- ONCE A DAY on all platforms: 19:00 UK, Short, Mid, Short, Mid, Short, Mid, then Sunday Long (YouTube only). 18 to 23 Dec were already queued; the extra 08:00 posts were removed and their videos kept in `stock/` (GitHub) and retimed.
- GitHub does ALL top-ups, daily, with no Claude usage (`.github/workflows/tdh-topup.yml`, also runs when state.json is pushed). It uses `stock/<file>.mp4` before rendering, so saved videos are reused.
- Claude runs ONLY Friday night (main) and Saturday late morning (backup). Both read `reports/last_run.md` first and stop if: no problems and the queue is longer than 3 days. Otherwise: recover failed posts, re-time past slots, fix the GitHub job. Claude never renders or tops up if GitHub is healthy.
- Buffer allows 10 scheduled posts per channel, so the queue holds about 10 days. GitHub refills one slot per day as posts publish.

- Echo reduced slightly on 18 Dec 2026 (owner request): video2.py ECHO is now the "softer" preset (between medium and strong). Applies to videos rendered from now on; videos already in Buffer or stock/ are unchanged. Do not raise it again unless asked.

## Learned 18 Dec 2026
- YouTube (Buffer) allows ONE post per day per channel. A second post on the same day fails with "daily posting limit reached". Never schedule two posts on one day. The 18 Dec 19:00 post failed for this reason; it is re-queued as w6_02_mid_yt (YouTube only, 8 Jan 2027).
- Long videos are now bitrate capped by length so they stay under 100 MB (a 12 minute long went over before).

## Long video days (owner rule, 18 Dec 2026)
- On the day of the long video (Sunday 19:00) YouTube gets ONLY the long video. TikTok and Instagram still get a normal portrait Short at 19:00 that day (companion entry `wN_NNc_short` with `channels: [tiktok, instagram]`). The planner (`week.py plan`) creates the companion automatically; `week.py companions` adds missing ones. CI honours `channels`.

## YouTube blocked on the Buffer Free plan (29 Dec 2026)
- Buffer now refuses NEW automatic YouTube posts on the Free plan ("Automatic publishing to YouTube is not available on the Free plan right now. Use notification scheduling (Notify Me) instead, or upgrade your plan"). Posts created earlier were still sent normally up to 28 Dec.
- ci_topup.py now sets `youtube_blocked: true` in state.json the first time it sees this, then keeps scheduling TikTok and Instagram as normal and skips YouTube (videos get `yt_missing: true`, long videos are skipped). It no longer fails every day.
- If the owner upgrades Buffer (or another YouTube route is set up): set `youtube_blocked` to false in state.json, then post the `yt_missing` videos to YouTube from the next free slots (one post per day per channel).

Update 29 Dec 2026: the YouTube refusal is no longer remembered in state.json. Every run tries YouTube again for the next video; if Buffer refuses, TikTok and Instagram still get scheduled and YouTube is retried on the next run. Buffer's status page says automatic YouTube publishing is off for Free plans because of Google Shorts limits.

## YOUTUBE ROUTE (31 Dec 2026, replaces the Buffer YouTube rules above)
- YouTube is NEVER sent to Buffer any more. Buffer holds TikTok and Instagram only (10 each). GitHub (`ci_topup.py`) renders and checks every video, uploads it to Buffer storage to get a public link (`yt_url` in state.json) and lists every YouTube video still to place in `youtube_plan.json` (title, description, video_url, due_uk, type short or video).
- Claude's weekly run places each item of `youtube_plan.json`: first in Metricool with MetricoolTDH (brand id 9461723, timezone Europe/London, providers youtube, youtubeData title, type short or video, privacy public, category PEOPLE_BLOGS, madeForKids false, autoPublish true, media = video_url). Metricool free plan holds 20 posts a month: count the month's scheduled posts with getScheduledPosts first. When the month is full, upload the video with ZapierTDH youtube_upload_video (selected_api YouTubeV4CLIAPI, action upload_video; it publishes immediately, so only run it on the due day, around the due time; one task per upload, never test or retry variations). Then set `yt_placed: true` for that id in state.json and push.
- Never place a video twice: list MetricoolTDH scheduled posts and check the channel's recent uploads (ZapierTDH find_video) for the same title first.
- A Short is posted every day on all platforms, long video days included. The long video (YouTube only, over 5 minutes, once a week) is a separate post on Sunday at 12:00 UK; Sunday 19:00 is a normal Short. Plans from 10 Jan 2027 follow this (week.py LONG_RULE_FROM).
- If the duas run out, the planner restarts from dua 1 with a different background clip (rule 6 of MIGRATION_GUIDE section 1). Keep repeating.
- The GitHub job fails (and emails the owner) when a YouTube video due within 72 hours is still in `youtube_plan.json`.

## YOUTUBE AUTOMATIC UPLOAD (31 Dec 2026, replaces the earlier GitHub firing idea; no GitHub secret is used, the repo is public)
- Zapier cannot schedule YouTube. The Zapier workflow "TDH YouTube Pull" (id 01a2c9b3-3f49-7203-be0a-0794aa6d05f2, ZapierTDH, Schedule by Zapier every day 11:45 UK) reads this public repo's state.json, finds every video that wants YouTube, has yt_url, yt_title and yt_desc, is not yt_placed and is due within the next 9 hours, waits until its due time (Sunday 12:00 long, every day 19:00 Short) and uploads it with the YouTube upload action. One fetch plus one upload per day is about 2 Zapier tasks a day.
- ci_topup.py (daily GitHub job) prepares yt_url, yt_title and yt_desc for each video when it creates the Buffer posts, so Zapier always has what it needs. It fails the run (owner gets an email) when a YouTube video due within 36 hours has no prepared link.
- Claude's weekly run may place videos in Metricool earlier to save Zapier tasks (month cap 20): after placing, set yt_placed true and yt_via metricool for that id in state.json and push at once. Zapier skips placed videos, so a video is never uploaded twice. Do this at least 14 hours before the due time, never closer, because Zapier reads state.json at 11:45 UK.
- Weekly check by Claude: ZapierTDH youtube_find_video must show each video due in the last week. The workflow's run history (list_workflow_runs) shows failures. If a video is missing, upload that one video once with youtube_upload_video and report it. Zapier tasks are scarce: no test calls, stop on the first failure and report.
