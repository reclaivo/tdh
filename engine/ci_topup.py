#!/usr/bin/env python3
"""The Dua Hour: daily top-up that runs on GitHub Actions, with no Claude involved.

What it does (in this order):
  1. counts the posts Buffer already holds per channel (limit: 10 per channel on this plan)
  2. plans the next week when fewer than 10 planned videos are left
  3. for the next planned videos, in time order: renders, checks, uploads to Buffer, schedules on TikTok + Instagram
     until Buffer has no room left; YouTube is NOT sent to Buffer (Free plan refuses it): each YouTube video gets a public
     link in state.json and an entry in youtube_plan.json for Claude to place via Metricool or Zapier
  4. marks them scheduled in state.json and writes reports/last_run.md

Safety rules (same as RUNBOOK.md): nothing is ever posted twice (a post with the same due time on a channel is
skipped), a video that fails any check is not scheduled, a slot that is already in the past stops the run and is
reported for Claude to fix, and any problem makes the run FAIL so GitHub emails the owner.

Usage:  python3 ci_topup.py --check      (no dependencies: prints work=yes/no for the workflow)
        python3 ci_topup.py              (full run; needs BUFFER_API_KEY, ffmpeg, Pillow)
        python3 ci_topup.py --dry-run    (no network: shows what it would send for the next video)
"""
import base64, datetime as dt, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = "/home/claude/dua_videos"
STATE = os.path.join(os.path.realpath(HERE), "..", "state.json") if "engine" in os.path.realpath(HERE) else f"{ROOT}/state.json"
STATE = os.path.realpath(STATE)
REPORT_DIR = os.path.join(os.path.dirname(STATE), "reports")

API, UPLOAD = "https://api.buffer.com", "https://uploads.buffer.com/uploads"
CH = {"tiktok": "6b1c71a05ead0a865d9d5f71", "instagram": "6b1c714b5ead0a865d9d5d0a"}   # Buffer takes TikTok and Instagram only
# YouTube: Buffer refuses automatic YouTube posts on the Free plan (Dec 2026). YouTube goes through Metricool (20 a month)
# and Zapier instead, placed by Claude's weekly run from youtube_plan.json. This script only prepares the video.
BUFFER_MEDIA = "https://buffer-media-uploads.s3.amazonaws.com"
LIMIT = 10                      # scheduled posts per channel on the current Buffer plan
MIN_LEAD = dt.timedelta(minutes=15)
CONTACT = "If you notice any mistake or issue in this video, please contact us at tdh@reclaivo.com"
DRY = "--dry-run" in sys.argv
KEY = os.environ.get("BUFFER_API_KEY", "")
LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True); LOG.append(s)


def uk_to_utc(local_iso):
    uk = dt.datetime.fromisoformat(local_iso).replace(tzinfo=ZoneInfo("Europe/London"))
    return uk.astimezone(dt.timezone.utc)


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def targets(v):
    """Buffer channels only (TikTok, Instagram). The long video and YouTube-only videos have none."""
    if v.get("channels"):
        return [c for c in v["channels"] if c in CH]
    return [] if v["kind"] == "long" else ["tiktok", "instagram"]


def wants_youtube(v):
    return "youtube" in v["channels"] if v.get("channels") else True


# ---------------------------------------------------------------- Buffer API
def http(url, data, headers, timeout=300):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            body = e.read()
            if e.code == 429:
                time.sleep(min(int(e.headers.get("Retry-After", "20")), 90)); continue
            raise RuntimeError(f"HTTP {e.code} from {url}: {body[:400]!r}")
    raise RuntimeError(f"gave up on {url} (rate limited)")


def gql(query, variables=None):
    if DRY:
        raise RuntimeError("dry run: no network")
    st, body = http(API, json.dumps({"query": query, "variables": variables or {}}).encode(),
                    {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    out = json.loads(body)
    if out.get("errors"):
        raise RuntimeError(f"GraphQL error: {json.dumps(out['errors'])[:500]}")
    return out["data"]


def org_id():
    orgs = gql("{ account { organizations { id name } } }")["account"]["organizations"]
    if len(orgs) != 1:
        raise RuntimeError(f"expected exactly one Buffer organization, found {[o['name'] for o in orgs]}")
    return orgs[0]["id"]


def posts_with_status(org, channel_id, status):
    q = """query($input: PostsInput!, $after: String){ posts(first: 100, after: $after, input: $input){
             edges{ node{ id dueAt status channelId text } } pageInfo{ hasNextPage endCursor } } }"""
    out, after = [], None
    while True:
        d = gql(q, {"input": {"organizationId": org, "filter": {"channelIds": [channel_id], "status": [status]}}, "after": after})["posts"]
        out += [e["node"] for e in d["edges"]]
        if not d["pageInfo"]["hasNextPage"]:
            return out
        after = d["pageInfo"]["endCursor"]


def upload_file(org, path):
    size = os.path.getsize(path)
    if size > 100 * 1024 * 1024:
        raise RuntimeError(f"{os.path.basename(path)} is {size/1e6:.0f} MB: over the 100 MB single-upload limit")
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    meta = f"filename {b64(os.path.basename(path))},organizationId {b64(org)}"
    with open(path, "rb") as f:
        data = f.read()
    st, body = http(UPLOAD, data, {"Authorization": f"Bearer {KEY}", "Tus-Resumable": "1.0.0",
                                   "Content-Type": "application/offset+octet-stream",
                                   "Upload-Length": str(size), "Upload-Metadata": meta}, timeout=900)
    a = json.loads(body)
    if st != 201 or not a.get("id"):
        raise RuntimeError(f"upload answered {st}: {body[:300]!r}")
    if a.get("status") != "ready":
        for wait in (5, 10, 20, 40):
            time.sleep(wait)
            d = gql("query($i: AssetsInput!){ assets(input:$i){ edges{ node{ id status } } } }",
                    {"i": {"organizationId": org, "ids": [a["id"]]}})
            n = d["assets"]["edges"][0]["node"]
            if n["status"] == "ready":
                break
            if n["status"] == "failed":
                raise RuntimeError("Buffer could not process the upload")
        else:
            raise RuntimeError("upload still processing after 75 s")
    return a["id"]


def create_post(channel, text, title, due_iso, asset_id, kind):
    md = {}
    if channel == "instagram":
        md = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    inp = {"text": text, "channelId": CH[channel], "schedulingType": "automatic", "mode": "customScheduled",
           "dueAt": due_iso, "needsApproval": False, "assets": [{"video": {"id": asset_id}}]}
    if md:
        inp["metadata"] = md
    if DRY:
        log("DRY create_post", channel, json.dumps({**inp, "text": inp["text"][:70] + "..."}, ensure_ascii=False))
        return "dry"
    d = gql("""mutation($input: CreatePostInput!){ createPost(input:$input){ __typename
                 ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }""", {"input": inp})["createPost"]
    if d["__typename"] != "PostActionSuccess":
        raise RuntimeError(f"{d['__typename']}: {d.get('message')}")
    return d["post"]["id"]


# ---------------------------------------------------------------- state helpers
def read_state():
    return json.load(open(STATE))


BUFFER_FROM = "2026-12-18"      # earlier slots belonged to Publer and are not ours to schedule


def pending(st):
    return sorted((v for v in st["videos"] if not v.get("scheduled") and not v.get("skipped") and v["when"] >= BUFFER_FROM),
                  key=lambda v: v["when"])


def counts_from_api(org):
    return {c: len(posts_with_status(org, i, "scheduled")) for c, i in CH.items()}


def set_output(**kw):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            for k, v in kw.items():
                f.write(f"{k}={v}\n")
    for k, v in kw.items():
        print(f"{k}={v}")


# ---------------------------------------------------------------- checks
def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                                  capture_output=True, text=True, check=True).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in j["streams"])
    return int(v["width"]), int(v["height"]), float(j["format"]["duration"]), has_audio


def check_video(v, path):
    """Automatic version of the frame/size checks. Returns a list of problems (empty = pass)."""
    bad = []
    w, h, T, audio = probe(path)
    want = (1920, 1080) if v["kind"] == "long" else (1080, 1920)
    if (w, h) != want:
        bad.append(f"size {w}x{h}, expected {want[0]}x{want[1]}")
    if not audio:
        bad.append("no audio track")
    if v["kind"] == "long" and T <= 300:
        bad.append(f"long video is {T:.0f} s, must be over 300 s")
    if v["kind"] != "long" and not (5 <= T <= 175):
        bad.append(f"portrait video is {T:.0f} s")
    if os.path.getsize(path) > 100 * 1024 * 1024:
        bad.append("file over 100 MB")
    # frame 0 is the thumbnail: the headline must be visible (bright text pixels) and the frame must not be blank
    for t, label in ((0, "frame 0"), (min(8, T / 2), "middle frame")):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf", "scale=270:480,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True).stdout
        if len(raw) < 270 * 480 // 2:
            bad.append(f"{label} could not be read"); continue
        if sum(1 for b in raw if b > 200) < 120:
            bad.append(f"{label} has no visible text")
    return bad


def build_caption(v):
    from publish import captions
    m = captions(v)
    text = m["caption"] if v["kind"] != "long" else f"{m['yt_title']}\n\n{m['caption']}"
    first = text.split("\n", 1)[0]
    if text.count(CONTACT) > 1:       # the contact line must appear once
        i = text.rfind(CONTACT)
        text = (text[:i].rstrip() + "\n\n" + text[i + len(CONTACT):].lstrip()).strip()
    for must in (CONTACT, "OpenDua", "Hisn al-Muslim"):
        if must not in text:
            raise RuntimeError(f"caption for {v['id']} is missing: {must}")
    if len(first) > 95 or any(ch in text for ch in "—–"):
        raise RuntimeError(f"caption rule broken for {v['id']} (title length or a dash)")
    return text, first


# ---------------------------------------------------------------- main
def needs_yt_text(v, now):
    return (v["when"] >= BUFFER_FROM and wants_youtube(v) and v.get("yt_url") and not v.get("yt_placed") and not v.get("skipped")
            and not (v.get("yt_title") and v.get("yt_desc")) and uk_to_utc(v["when"]) > now)


def yt_pending(st, now):
    """Videos that must still be placed on YouTube (Metricool or Zapier) by Claude's weekly run."""
    out = []
    for v in sorted(st["videos"], key=lambda x: x["when"]):
        if v["when"] >= BUFFER_FROM and wants_youtube(v) and not v.get("yt_placed") and not v.get("skipped") and v.get("yt_url"):
            if uk_to_utc(v["when"]) > now:
                out.append(v)
    return out


def write_youtube_plan(st, now):
    items = []
    for v in yt_pending(st, now):
        try:
            text, title = build_caption(v)
        except Exception as e:
            log(f"youtube plan: caption for {v['id']} failed: {e}"); continue
        items.append({"id": v["id"], "due_uk": v["when"], "type": "video" if v["kind"] == "long" else "short",
                      "title": title, "description": text.split("\n", 1)[1].strip() if "\n" in text else text, "video_url": v["yt_url"]})
    if not DRY:
        json.dump({"updated": now.strftime("%Y-%m-%d %H:%M UTC"),
                   "how": "Claude places each item on YouTube via MetricoolTDH (brand 9461723, 20 posts a month) or ZapierTDH youtube_upload_video, "
                          "then sets yt_placed true for that id in state.json. Long video: Sunday 12:00 UK, a Short is posted every day at 19:00 UK.",
                   "items": items}, open(os.path.join(os.path.dirname(STATE), "youtube_plan.json"), "w"), indent=1, ensure_ascii=False)
    return items


def main():
    now = dt.datetime.now(dt.timezone.utc)
    st = read_state()
    queue = pending(st)

    if "--check" in sys.argv:
        # cheap pre-check (no dependencies): is there anything to do?
        if not KEY:
            set_output(work="no", reason="no BUFFER_API_KEY secret"); return 1
        try:
            org = org_id(); counts = counts_from_api(org)
        except Exception as e:
            print("CHECK FAILED:", e); set_output(work="no", reason="api error"); return 1
        print("scheduled per channel:", counts)
        work = len(queue) < 10                                    # needs planning
        for v in queue[:3]:
            ch = targets(v)
            if (not ch and wants_youtube(v) and not v.get("yt_url")) or any(counts[c] < LIMIT for c in ch):
                work = True
        if any(needs_yt_text(v, now) for v in st["videos"]):
            work = True                                           # a prepared video still lacks its YouTube title or description
        set_output(work="yes" if work else "no", reason=f"counts {counts}, planned left {len(queue)}")
        return 0

    problems, done = [], []
    org = None if DRY else org_id()
    counts = {c: 0 for c in CH} if DRY else counts_from_api(org)
    before = dict(counts)
    existing = {}
    if not DRY:
        for c, i in CH.items():
            existing[c] = {p["dueAt"][:16] for p in posts_with_status(org, i, "scheduled")}
        try:  # failed posts are not fixed here: Claude's backup runs recover them; we only report them
            for c, i in CH.items():
                failed = posts_with_status(org, i, "error")
                if failed:
                    problems.append(f"{len(failed)} failed post(s) on {c}: Claude's backup run must recover them")
        except Exception as e:
            log("could not list failed posts:", e)
    log(f"Buffer holds per channel: {before}")

    # 1. plan ahead
    if len(queue) < 10 and not DRY:
        weeks = [int(v["id"].split("_")[0][1:]) for v in st["videos"]]
        last_day = max(dt.date.fromisoformat(v["when"][:10]) for v in st["videos"])
        wk, start = max(weeks) + 1, last_day + dt.timedelta(days=1)
        log(f"planning week {wk} from {start}")
        subprocess.run([sys.executable, "week.py", "plan", str(wk), str(start)], cwd=ROOT, check=True)
        st = read_state(); queue = pending(st)

    # 2. prepare in time order: TikTok and Instagram go to Buffer until it has no room; YouTube videos are uploaded
    #    to Buffer storage only (to get a public link) and listed in youtube_plan.json for Claude to place.
    warnings = []
    for v in queue:
        chans = targets(v)
        due = uk_to_utc(v["when"])
        if due <= now + MIN_LEAD:
            problems.append(f"{v['id']} slot {v['when']} UK is already in the past or too close: Claude must re-time the queue")
            break
        full = [c for c in chans if counts[c] >= LIMIT and due.strftime("%Y-%m-%dT%H:%M") not in existing.get(c, set())]
        if full:
            log(f"stop: no room on {full} for {v['id']}"); break
        week = v["id"].split("_")[0][1:]
        shape = "landscape" if v["kind"] == "long" else "portrait"
        path = f"{ROOT}/out_week{week}/{v['id']}_{shape}.mp4"
        try:
            stock = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "stock", os.path.basename(path))
            if not os.path.exists(path) and os.path.exists(stock):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                import shutil; shutil.copy(stock, path); log(f"using stored video {os.path.basename(path)} from GitHub")
            if not os.path.exists(path):
                subprocess.run([sys.executable, "week.py", "render", week, v["id"]], cwd=ROOT, check=True)
                st = read_state(); v = next(x for x in st["videos"] if x["id"] == v["id"])
            bad = check_video(v, path)
            if bad:
                problems.append(f"{v['id']} failed checks and was NOT scheduled: {'; '.join(bad)}")
                break
            text, title = build_caption(v)
            asset = "dry" if DRY else upload_file(org, path)
            for c in chans:
                if due.strftime("%Y-%m-%dT%H:%M") in existing.get(c, set()):
                    log(f"{v['id']} already on {c}, skipped"); continue
                create_post(c, text, title, iso(due), asset, v["kind"])
                counts[c] += 1
            if DRY:
                break
            for x in st["videos"]:
                if x["id"] == v["id"]:
                    x["scheduled"] = True
                    if wants_youtube(v) and not x.get("yt_url"):
                        x["yt_url"] = f"{BUFFER_MEDIA}/{org}/{asset}"
                        x["yt_title"] = title
                        x["yt_desc"] = text.split("\n", 1)[1].strip() if "\n" in text else text
            json.dump(st, open(STATE, "w"), indent=1, ensure_ascii=False)
            done.append(f"{v['id']} {v['when']} UK on {', '.join(chans) or 'no Buffer channel'}" + (" + YouTube plan" if wants_youtube(v) else ""))
            log("prepared", done[-1])
        except Exception as e:
            problems.append(f"{v['id']}: {e}")
            break

    # 2b. backfill the YouTube title and description for videos prepared before those fields existed
    st = read_state()
    for v in st["videos"]:
        if needs_yt_text(v, now):
            try:
                text, title = build_caption(v)
                v["yt_title"] = title
                v["yt_desc"] = text.split("\n", 1)[1].strip() if "\n" in text else text
                log("backfilled YouTube text for", v["id"])
            except Exception as e:
                problems.append(f"{v['id']}: YouTube text could not be built: {e}")
    if not DRY:
        json.dump(st, open(STATE, "w"), indent=1, ensure_ascii=False)

    # 3. YouTube: the Zapier workflow "TDH YouTube Pull" reads state.json from this public repo and uploads each video at its
    #    due time (no secret needed). Here we only warn when a video due soon has no public video link prepared yet.
    st = read_state()
    plan_items = write_youtube_plan(st, now)
    for v in st["videos"]:
        if v["when"] >= BUFFER_FROM and wants_youtube(v) and not v.get("yt_placed") and not v.get("skipped") and not v.get("yt_url"):
            hrs = (uk_to_utc(v["when"]) - now).total_seconds() / 3600
            if 0 < hrs < 36:
                problems.append(f"YouTube video {v['id']} due {v['when']} UK has no prepared video link yet, Zapier cannot upload it")

    # 4. report
    last = {}
    if not DRY:
        for c, i in CH.items():
            ds = sorted(p["dueAt"] for p in posts_with_status(org, i, "scheduled"))
            last[c] = ds[-1] if ds else "none"
    os.makedirs(REPORT_DIR, exist_ok=True)
    rep = [f"# Last GitHub top-up: {now:%Y-%m-%d %H:%M} UTC", "",
           f"- Prepared this run: {len(done)}", *[f"  - {d}" for d in done],
           f"- Buffer posts held before: {before}", f"- Buffer posts held now: {counts}", f"- Last scheduled post per channel: {last}",
           f"- YouTube videos waiting (Zapier uploads each at its due time unless Claude placed it in Metricool): {len(plan_items)}", *[f"  - {i['id']} {i['due_uk']}" for i in plan_items],
           *[f"- Note: {w}" for w in warnings],
           f"- Problems: {'none' if not problems else ''}", *[f"  - {p}" for p in problems], "", "## Log", *[f"    {l}" for l in LOG]]
    if not DRY:
        open(os.path.join(REPORT_DIR, "last_run.md"), "w").write("\n".join(rep) + "\n")
    print("\n".join(rep[:14]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
