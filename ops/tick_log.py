"""One summary line per tick, appended to $VEASY_HOME/logs/tick.log.

The tick used to throw `queue run` away (`>/dev/null 2>&1`) and tail the posting scripts to nowhere, so for two days
nobody could say how many jobs were queued, tried, held or posted. Now the tick keeps the outputs of its steps in
files, and this turns them into one greppable line:

    2026-12-17T18:30:12Z tick new=12 queued=118 stale=0 attempted=4 done=2 held=0 failed=1 retry=1 posted_tg=2 posted_fb=1 secs=1830

  new        clusters ops.daily queued this tick (its picks)       queued   jobs waiting in the queue after the run
  stale      retired this tick, never rendered                     attempted/done/held/failed/retry   the run's jobs
  retry      attempts that went back to the queue (transient)      posted_tg/posted_fb   videos sent this tick
  secs       how long the run took                                 busy=1   another worker held the queue

    python -m ops.tick_log --run run.json --daily daily.json --telegram "telegram: 2 posted" --since 2026-12-17T18:11:00Z
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _json(path):
    """A step's saved output: the JSON it printed (it may be preceded by other lines), or {} when it printed none."""
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, TypeError):
        return {}
    for start in [m.start() for m in re.finditer(r"^\{", text, re.M)] or [text.find("{")]:
        if start < 0:
            continue
        try:
            return json.loads(text[start:])
        except ValueError:
            continue
    return {}


def telegram_posted(text):
    """`ops.telegram_top`'s last line: "telegram: 2 posted, 1 held by KAeasy" -> 2 (0 when it posted nothing)."""
    m = re.search(r"telegram:\s*(\d+)\s+posted", text or "")
    return int(m.group(1)) if m else 0


def facebook_posted(ledger, since):
    """Reels the Facebook lane sent since `since` (ISO, Z): its ledger records each post with its time."""
    try:
        posted = (json.loads(pathlib.Path(ledger).read_text(encoding="utf-8")) or {}).get("posted") or {}
    except (OSError, ValueError):
        return 0
    cut = (since or "").replace("+00:00", "Z")
    return sum(1 for v in posted.values() if isinstance(v, dict) and str(v.get("at") or "") >= cut)


def line(run=None, daily=None, tg=0, fb=0, now=None):
    """The tick's one line from queue.run's JSON (its `summary`), ops.daily's JSON and the two posting counts."""
    s = (run or {}).get("summary") or {}
    now = now or dt.datetime.now(dt.timezone.utc)
    parts = [now.strftime("%Y-%m-%dT%H:%M:%SZ"), "tick",
             f"new={len((daily or {}).get('picks') or []) if daily else '?'}",
             f"queued={s.get('queued', '?')}", f"stale={s.get('stale', 0)}", f"attempted={s.get('attempted', 0)}",
             f"done={s.get('done', 0)}", f"held={s.get('held', 0)}", f"failed={s.get('failed', 0)}",
             f"retry={s.get('retry', 0)}", f"posted_tg={tg}", f"posted_fb={fb}"]
    if s.get("seconds") is not None:
        parts.append(f"secs={s['seconds']}")
    if s.get("busy"):
        parts.append("busy=1")
    if not s:
        parts.append("run=none")  # the queue step printed nothing: it crashed or was skipped
    return " ".join(parts)


def log_path():
    from tt_shorts import store
    return store.home() / "logs" / "tick.log"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", help="the file `queue run` printed its JSON to")
    ap.add_argument("--daily", help="the file ops.daily printed its JSON to")
    ap.add_argument("--telegram", default="", help="ops.telegram_top's last line")
    ap.add_argument("--since", default="", help="the tick's start (ISO, Z): Facebook posts after it are counted")
    ap.add_argument("--fb-ledger", default=str(ROOT / "data" / "facebook-posted.json"))
    ap.add_argument("--log", help="default: $VEASY_HOME/logs/tick.log")
    a = ap.parse_args(argv)
    text = line(_json(a.run) if a.run else None, _json(a.daily) if a.daily else None, telegram_posted(a.telegram),
                facebook_posted(a.fb_ledger, a.since))
    path = pathlib.Path(a.log) if a.log else log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
