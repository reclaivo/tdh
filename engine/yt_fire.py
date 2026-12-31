#!/usr/bin/env python3
"""The Dua Hour: fires due YouTube uploads through the Zapier workflow "TDH YouTube Upload".

Zapier cannot schedule YouTube posts, so GitHub supplies the timing: this script runs every 15 minutes in the hours around
12:00 and 19:00 UK. For every video in state.json that wants YouTube, has a public video link (yt_url), is not placed yet
(yt_placed) and is due now, it POSTs title, description and link to the Zapier catch hook (secret ZAPIER_YT_HOOK).
Claude may place videos in Metricool earlier (then yt_placed is true and this script skips them).
Never posts twice: yt_placed is saved and pushed straight after each successful call. Never posts a video more than
36 hours late (reported instead). Exit code 1 (GitHub emails the owner) when something due could not be fired.
"""
import datetime as dt, json, os, subprocess, sys, urllib.error, urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
STATE = os.path.join(ROOT, "state.json")
HOOK = os.environ.get("ZAPIER_YT_HOOK", "")
DRY = "--dry-run" in sys.argv
BUFFER_FROM = "2026-12-18"
MAX_LATE = dt.timedelta(hours=36)


def due_utc(when):
    return dt.datetime.fromisoformat(when).replace(tzinfo=ZoneInfo("Europe/London")).astimezone(dt.timezone.utc)


def wants_youtube(v):
    return "youtube" in v["channels"] if v.get("channels") else True


def save_and_push(st, vid):
    json.dump(st, open(STATE, "w"), indent=1, ensure_ascii=False)
    if DRY:
        return
    run = lambda *a: subprocess.run(a, cwd=ROOT, check=True, capture_output=True, text=True)
    run("git", "config", "user.name", "The Dua Hour"); run("git", "config", "user.email", "tdh@reclaivo.com")
    run("git", "add", "state.json")
    run("git", "commit", "-qm", f"YouTube upload fired for {vid}")
    for _ in range(3):
        try:
            run("git", "pull", "--rebase", "-q", "-X", "theirs", "origin", "tdh-engine"); run("git", "push", "-q", "origin", "HEAD:tdh-engine"); return
        except subprocess.CalledProcessError as e:
            err = e.stderr
    raise RuntimeError(f"could not push state after firing {vid}: {err[:200]}")


def main():
    now = dt.datetime.now(dt.timezone.utc)
    st = json.load(open(STATE))
    due = [v for v in sorted(st["videos"], key=lambda x: x["when"])
           if v["when"] >= BUFFER_FROM and wants_youtube(v) and v.get("yt_url") and not v.get("yt_placed") and not v.get("skipped")
           and due_utc(v["when"]) <= now]
    problems = []
    if not due:
        print("nothing due"); return 0
    if not HOOK and not DRY:
        print("ZAPIER_YT_HOOK secret is missing"); return 1
    for v in due:
        late = now - due_utc(v["when"])
        if late > MAX_LATE:
            problems.append(f"{v['id']} was due {v['when']} UK and is more than 36 hours late: not fired, Claude must handle it"); continue
        body = {"title": v["yt_title"], "description": v["yt_desc"], "video_url": v["yt_url"], "privacy": "public"}
        if len(body["title"]) > 95 or "—" in json.dumps(body, ensure_ascii=False):
            problems.append(f"{v['id']}: title too long or a dash in the text, not fired"); continue
        if DRY:
            print("DRY would fire", v["id"], v["when"], body["title"]); continue
        req = urllib.request.Request(HOOK, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                ok = 200 <= r.status < 300
        except Exception as e:
            problems.append(f"{v['id']}: Zapier hook failed: {e}"); continue
        if not ok:
            problems.append(f"{v['id']}: Zapier hook answered an error"); continue
        v["yt_placed"] = True; v["yt_via"] = "zapier"; v["yt_fired_at"] = now.strftime("%Y-%m-%d %H:%M UTC")
        save_and_push(st, v["id"])
        print("fired", v["id"], v["when"])
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
