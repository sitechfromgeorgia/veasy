"""Post the day's most significant finished videos to Telegram, once each.

Reads the queue's done jobs from the last 24 hours, highest priority first, and stops at ten.
A small marker file keeps a second run (the 01:00 batch) from posting the same video again.
"""
import datetime as dt
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tt_shorts import quarantine, queue, social_copy, telegram  # noqa: E402

MARK = ROOT / "data" / "telegram-posted.json"
# Owner, 2026-11-17: "ტელეგრამზეც 15-20 რილსი გააკეთე ჯამში ჯობს, არ აკეთო მეტი". Twenty is the
# ceiling, not a target: the dispatcher stops here and the Facebook lane uses the same number, so the
# day cannot silently grow past what the owner asked for.
LIMIT = 20
AGE_HOURS = 18  # a story older than this is stale: the video lane must not post yesterday's news
TG_NEWS_STATE = pathlib.Path(os.environ.get("TG_NEWS_STATE", "/root/sitech/scripts/analysis/.tg_news_posted.json"))


def main() -> int:
    cutoff = dt.datetime.now().timestamp() - 12 * 3600
    today = dt.date.today().isoformat()
    state = json.loads(MARK.read_text(encoding="utf-8")) if MARK.exists() else {}
    posted_ids = set(state.get("ids") or [])
    if not isinstance(state.get("messages"), dict):
        state["messages"] = {}  # survives midnight: an id is posted once, ever
    # One shared ledger across the two lanes: the news cards (tg_news.py) and the video lane
    # used to post the same cluster twice (audit 2026-11-04: 25515/25527/25534).
    # 2026-12-17: the news lane now carries every story the site shows, so skipping its clusters stopped every video
    # (149457 posted to Facebook and was skipped here). A video whose story already has a card now answers that card
    # (reply_parameters, same channel): one story, its video attached. TG_VIDEO_REPLY=0 restores the old skip.
    news_msgs: dict[int, int] = {}
    try:
        for k, v in (json.loads(TG_NEWS_STATE.read_text(encoding="utf-8")).get("posted") or {}).items():
            news_msgs[int(k)] = int((v or {}).get("msg") or 0) if isinstance(v, dict) else 0
    except Exception:
        pass
    news_clusters: set[int] = set(news_msgs)
    reply_mode = os.environ.get("TG_VIDEO_REPLY", "1") != "0"
    count = state.get("count", 0) if state.get("day") == today else 0
    if count >= LIMIT:
        print(f"telegram: 0 posted (daily limit {LIMIT} reached)")
        return 0
    done = []
    for job in queue.listing("done", 400):
        result = job.get("result") or {}
        file = result.get("file")
        if not file or not pathlib.Path(file).exists():
            continue
        if pathlib.Path(file).stat().st_mtime < cutoff:
            continue
        if job["id"] in posted_ids:
            continue
        ref = int(job.get("ref") or 0)
        if ref in news_clusters and not (reply_mode and news_msgs.get(ref)):
            continue
        # The 12 h gate above reads the render's mtime, which is the post time, not the story's
        # age; the story's own date is the honest freshness signal.
        try:
            st = json.loads(pathlib.Path(job["story"]).read_text(encoding="utf-8"))
            when = dt.datetime.fromisoformat(str(st.get("date") or "").replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt.timezone.utc)
            if (dt.datetime.now(dt.timezone.utc) - when).total_seconds() > AGE_HOURS * 3600:
                continue
        except Exception:
            pass
        done.append((job.get("priority") or 0, job, file))
    done.sort(key=lambda x: -x[0])
    sent = 0
    held = 0
    for _, job, file in done:
        if count >= LIMIT:
            break
        title = ""
        private = False
        try:
            story = json.loads(pathlib.Path(job["story"]).read_text(encoding="utf-8"))
            private = story.get("private") is True or story.get("visibility") == "private"
            hook = next((s for s in story.get("scenes", []) if s.get("type") == "hook"), {})
            title = " ".join(hook.get("lines") or []) or story.get("narration", "")[:90]
        except Exception:
            pass
        if private:
            # An embargoed piece never reaches the channel: the owner publishes it himself or not at all.
            continue
        link = f"https://tbilisi.today/stories/{job.get('ref')}"
        # Nothing goes to the channel unchecked (audit 2026-12-15, P0-3): KAeasy fixes the title and refuses a
        # strict error that remains. A held job is quarantined, not sent, and does not use up the daily limit.
        try:
            title, _findings = social_copy.guard(title, field="title")
        except social_copy.Blocked as b:
            new = quarantine.hold(b, "telegram_top", job.get("ref") or job["id"], "telegram")
            print(f"telegram: HELD job {job['id']} ref {job.get('ref')}: {'; '.join(b.reasons[:3])}"
                  + ("" if new else " (already quarantined)"), file=sys.stderr)
            held += 1
            continue
        caption = f"{title}\n\n{link}"
        buttons = [[{"text": "სრულად წაკითხვა", "url": link}],
                   [{"text": "tbilisi.today", "url": "https://tbilisi.today"}]]
        try:
            kw: dict = {"buttons": buttons}
            reply_to = news_msgs.get(int(job.get("ref") or 0)) if reply_mode else None
            if reply_to:
                kw["reply_to"] = reply_to
            mid = telegram.send_video(file, caption, **kw)
            if mid:
                posted_ids.add(job["id"])
                count += 1
                sent += 1
                # The message id is the only handle that lets a caption be corrected after publishing.
                if isinstance(state.get("messages"), dict) is False:
                    state["messages"] = {}
                state["messages"][job["id"]] = int(mid)
                # One corpus record per published text, so a daily reviewer reads what went out.
                try:
                    from tt_shorts import corpus
                    corpus.record("caption", job.get("ref") or job["id"], "telegram", caption or "")
                    if isinstance(story, dict):
                        corpus.record_story(story, surface="telegram")
                except Exception:  # noqa: BLE001 - the corpus must never fail a publish
                    pass
                MARK.parent.mkdir(parents=True, exist_ok=True)
                MARK.write_text(json.dumps({"ids": sorted(posted_ids), "messages": state["messages"],
                                            "day": today, "count": count}), encoding="utf-8")
        except Exception as e:
            print(f"telegram: {type(e).__name__}: {e}")
    print(f"telegram: {sent} posted" + (f", {held} held by KAeasy" if held else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
