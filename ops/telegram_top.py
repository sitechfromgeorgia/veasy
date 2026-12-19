"""Post the day's most significant finished videos to Telegram, once each.

Reads the queue's done jobs from the last 24 hours, highest priority first, and stops at ten.
A small marker file keeps a second run (the 01:00 batch) from posting the same video again.
"""
import datetime as dt
import html
import json
import os
import pathlib
import sys
from typing import NamedTuple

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

# The post's look (owner, 2026-12-19: the description looked cheap and the buttons sat badly): the same shape as the
# channel's news cards (tg_channel.compose / tg_news.news_markup): a bold badge line, a bold title, and every link in
# the buttons, none in the text. The utm pair is the one the brand pack's link.qr and package.py already give
# Telegram (`utm_source=telegram&utm_medium=video`); the cards themselves carry no utm.
SITE = "https://tbilisi.today"
UTM = "utm_source=telegram&utm_medium=video"
READ_LABEL = "📖 სრულად წაკითხვა"
SITE_LABEL = "🌐 tbilisi.today"
PARSE_MODE = "HTML"
# telegram.send_video cuts a caption at 1000 characters without looking at tags; a title this long is never real
# (a hook is three short lines), so the cap only keeps a broken story from sending a cut-open <b>.
TITLE_MAX = 300


class Post(NamedTuple):
    caption: str      # what is sent, in `parse_mode`: the badge line and the title in <b>, escaped
    text: str         # the same words as a reader sees them, without markup: this is what the corpus records
    buttons: list     # inline keyboard rows
    parse_mode: str


def _cut(text: str, limit: int) -> str:
    """At most `limit` characters, cut at a word and marked with an ellipsis; a shorter text is returned as it is."""
    if len(text) <= limit:
        return text
    head = text[:limit - 1]
    space = head.rfind(" ")
    return (head[:space] if space > limit // 2 else head).rstrip(" ,;:-") + "…"


def build_post(title: str, ref, category: str | None = None) -> Post:
    """The caption and the inline buttons of one video post. Pure: no network, no file but the brand pack.

    `title` is already KAeasy-guarded (main() holds the job when the guard refuses); `category` is the story's
    pack key (`crime`). The first line is Facebook's own (`social_copy.badge`, the default pack: this is the
    tbilisi.today channel): "🎬 ვიდეო · კრიმინალი", so both lanes name a story's kind the same way. One row of
    two buttons: the story page and the front page.
    """
    header = social_copy.badge("video", category=category)
    lines = [x for x in (header, _cut(social_copy.clean(title), TITLE_MAX)) if x]
    return Post(
        caption="\n\n".join(f"<b>{html.escape(x, quote=False)}</b>" for x in lines),
        text="\n\n".join(lines),
        buttons=[[{"text": READ_LABEL, "url": f"{SITE}/stories/{ref}?{UTM}"},
                  {"text": SITE_LABEL, "url": f"{SITE}/?{UTM}"}]],
        parse_mode=PARSE_MODE,
    )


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
        category = None
        private = False
        try:
            story = json.loads(pathlib.Path(job["story"]).read_text(encoding="utf-8"))
            private = story.get("private") is True or story.get("visibility") == "private"
            hook = next((s for s in story.get("scenes", []) if s.get("type") == "hook"), {})
            title = " ".join(hook.get("lines") or []) or story.get("narration", "")[:90]
            category = str(story.get("category") or "") or None
        except Exception:
            pass
        if private:
            # An embargoed piece never reaches the channel: the owner publishes it himself or not at all.
            continue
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
        try:
            post = build_post(title, job.get("ref"), category)
            kw: dict = {"buttons": post.buttons, "parse_mode": post.parse_mode}
            reply_to = news_msgs.get(int(job.get("ref") or 0)) if reply_mode else None
            if reply_to:
                kw["reply_to"] = reply_to
            mid = telegram.send_video(file, post.caption, **kw)
            if mid:
                posted_ids.add(job["id"])
                count += 1
                sent += 1
                # The message id is the only handle that lets a caption be corrected after publishing.
                if isinstance(state.get("messages"), dict) is False:
                    state["messages"] = {}
                state["messages"][job["id"]] = int(mid)
                # One corpus record per published text, so a daily reviewer reads what went out: the words a
                # reader sees (the badge line and the title), not the markup they were sent in.
                try:
                    from tt_shorts import corpus
                    corpus.record("caption", job.get("ref") or job["id"], "telegram", post.text or "")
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
