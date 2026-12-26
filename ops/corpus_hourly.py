"""The hourly language review: agy reads what was published since the last good run and teaches KAeasy.

The owner, 2026-12-15: agy checks the published texts every hour and writes what it finds into KAeasy. The
daily run (`ops.corpus_review`, 05:10) stays as the backstop; this one is the incremental lane in front of it,
so a defect found at 10:00 is a warning in the gate by 11:00 instead of tomorrow.

One command, no arguments needed:

    python -m ops.corpus_hourly run               # read what is new, ask agy, propose, verify, compile
    python -m ops.corpus_hourly run --dry         # show what would be read; no agy call, no state change
    python -m ops.corpus_hourly propose --wrong "..." --right "..." --quote "the sentence" --why "..."

`propose` is the tool for an agy session that has found one defect by hand: it goes through the same intake as a
batch finding (the wrong form must occur in the quote, both sides must be Georgian, the allow-lists and the word
index decide what happens next). Nothing here can make a rule directly.

What is read, all of it already public (read-only D1 through the shim, plus the corpus and the post ledgers):
    summaries      story_clusters.summary_ka for clusters updated since the watermark
    threads        story_threads title and summary, which cover story topics too
    analysis       tt_analysis pieces (title, summary and the start of the body)
    posts          titles the Telegram and Facebook news lanes posted (their state files)
    video / cards  today's and yesterday's corpus records of kind caption, reel and card

Budget: a call is made for a full page (`FULL_PAGE` characters) or when something has waited `MAX_WAIT_H` hours. The model thinks
about as long over eight thousand characters as over twenty-four: on 2026-12-26 the 17 readings of a day, put together into 6
pages, gave 12 of the same 13 corrections for half of the tokens. At most `TT_HOURLY_MAX_CALLS` agy calls per run (default 2) and
`TT_HOURLY_DAY_CALLS` per Tbilisi day (default 30), one call per 24k characters, the same chunk the daily run uses. Texts beyond the
budget stay unseen and are read next hour. agy only: this lane never falls back to the writer model. When agy is down the run says
so, counts a failed run, leaves the watermark where it was and exits 0, so the next hour retries and nothing
upstream waits for it.

State: `<corpus dir>/hourly_state.json` (watermark, the keys already read for 3 days, calls per day).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tt_shorts import corpus  # noqa: E402

TBILISI = dt.timezone(dt.timedelta(hours=4))
STATE = corpus.CORPUS / "hourly_state.json"
CHUNK_CHARS = 24000
FULL_PAGE = int(os.environ.get("TT_HOURLY_FULL_PAGE", 18000))
MAX_WAIT_H = float(os.environ.get("TT_HOURLY_MAX_WAIT_H", 4))
PER_RECORD = 1200
MIN_TEXT = 20
KEEP_DAYS = 4
SUMMARY_LOOKBACK_DAYS = 3  # how long after a cluster appears its summary may still arrive
POST_STATES = {"telegram": "/root/sitech/scripts/analysis/.tg_news_posted.json",
               "facebook": "/root/sitech/scripts/analysis/.fb_news_posted.json"}
ATTEST_INDEX = os.environ.get("TT_ATTEST_PATH") or str(corpus.CORPUS / "attest")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(t: dt.datetime | None = None) -> str:
    return (t or _now()).astimezone(TBILISI).strftime("%Y-%m-%d")


def _key(kind: str, ref, surface: str, text: str) -> str:
    return hashlib.sha1(f"{kind}|{ref}|{surface}|{text}".encode()).hexdigest()[:16]


def _rec(kind: str, ref, surface: str, text: str, stamp: str | None = None) -> dict | None:
    text = (text or "").strip()
    if len(text) < MIN_TEXT:
        return None
    rec = {"key": _key(kind, ref, surface, text), "kind": kind, "ref": str(ref), "surface": surface, "text": text}
    if stamp:
        rec["stamp"] = stamp.replace(" ", "T")
    return rec


# State -----------------------------------------------------------------------------------------------------------

def load_state(path: pathlib.Path | None = None) -> dict:
    p = path or STATE
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st.setdefault("watermark", None)
    st.setdefault("seen", {})
    st.setdefault("calls", {})
    return st


def save_state(st: dict, path: pathlib.Path | None = None, now: dt.datetime | None = None) -> None:
    p = path or STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    cutoff = ((now or _now()) - dt.timedelta(days=KEEP_DAYS)).astimezone(TBILISI).strftime("%Y-%m-%d")
    st["seen"] = {k: d for k, d in st["seen"].items() if d >= cutoff}
    st["calls"] = {d: n for d, n in st["calls"].items() if d >= cutoff}
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


# Sources ---------------------------------------------------------------------------------------------------------

def _d1(sql: str, params: list | None = None) -> list[dict]:
    from ops.corpus_site import d1
    return d1(sql, params)


def read_summaries(since: str) -> list[dict]:
    """Summaries of clusters first seen in the last SUMMARY_LOOKBACK_DAYS. The filter is the cluster's age, not
    a write time, because the summary writers do not touch `last_updated_at` (measured 2026-12-17: the newest
    summary belonged to a cluster last updated three days earlier). The keys already read decide what is new."""
    rows = _d1("SELECT id, summary_ka, first_seen_at FROM story_clusters WHERE replace(first_seen_at,' ','T') > ?1 "
               "AND summary_ka IS NOT NULL AND length(summary_ka) >= 20 ORDER BY id",
               [_iso(dt.datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
                     - dt.timedelta(days=SUMMARY_LOOKBACK_DAYS))])
    return [r for r in (_rec("story", x["id"], "summary", x["summary_ka"], x.get("first_seen_at")) for x in rows) if r]


def read_threads(since: str) -> list[dict]:
    rows = _d1("SELECT id, slug, title_ka, summary_ka FROM story_threads WHERE replace(updated_at,' ','T') > ?1 "
               "ORDER BY id", [since])
    out = []
    for x in rows:
        for surface, text in (("thread-title", x.get("title_ka")), ("thread-summary", x.get("summary_ka"))):
            r = _rec("thread", x.get("slug") or x["id"], surface, text)
            if r:
                out.append(r)
    return out


def read_analysis(since: str) -> list[dict]:
    rows = _d1("SELECT slug, title, summary, substr(body_md, 1, 3000) body FROM tt_analysis "
               "WHERE replace(COALESCE(published_at, created_at),' ','T') > ?1 ORDER BY id", [since])
    out = []
    for x in rows:
        for surface, text in (("analysis-title", x.get("title")), ("analysis-summary", x.get("summary")),
                              ("analysis-body", x.get("body"))):
            r = _rec("analysis", x["slug"], surface, text)
            if r:
                out.append(r)
    return out


def read_posts(since: str, states: dict[str, str] | None = None) -> list[dict]:
    out = []
    for surface, path in (states or POST_STATES).items():
        try:
            posted = json.loads(pathlib.Path(path).read_text(encoding="utf-8")).get("posted") or {}
        except (OSError, ValueError):
            continue
        for cid, v in posted.items():
            if isinstance(v, dict) and str(v.get("at") or "") > since:
                r = _rec("post", cid, surface, v.get("title"))
                if r:
                    out.append(r)
    return out


def read_corpus(days: list[str]) -> list[dict]:
    out = []
    for d in days:
        for x in corpus.load(d):
            if x.get("kind") in ("caption", "reel", "card"):
                r = _rec(x["kind"], x.get("ref"), x.get("surface") or "", x.get("text"))
                if r:
                    out.append(r)
    return out


SOURCES = ("summaries", "threads", "analysis", "posts", "corpus")


def collect(since: str, now: dt.datetime | None = None) -> tuple[list[dict], dict, list[str]]:
    """Every record of every source newer than `since`. A source that fails is reported and skipped: one dead
    table must not stop the other four from being read."""
    now = now or _now()
    days = sorted({_day(now), _day(now - dt.timedelta(hours=26))})
    readers = {"summaries": lambda: read_summaries(since), "threads": lambda: read_threads(since),
               "analysis": lambda: read_analysis(since), "posts": lambda: read_posts(since),
               "corpus": lambda: read_corpus(days)}
    records, counts, errors = [], {}, []
    for name in SOURCES:
        try:
            got = readers[name]()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {type(e).__name__}: {str(e)[:120]}")
            counts[name] = None
            continue
        counts[name] = len(got)
        records.extend(got)
    return records, counts, errors


# Review ----------------------------------------------------------------------------------------------------------

def digest(records: list[dict]) -> str:
    blocks = []
    for r in records:
        text = r["text"]
        if len(text) > PER_RECORD:
            cut = text.rfind(" ", 0, PER_RECORD)
            text = text[:cut if cut > 0 else PER_RECORD] + " …"
        blocks.append(f"[{r['kind']}/{r['surface']} {r['ref']}]\n{text}")
    return "\n\n---\n\n".join(blocks)


def chunks_of(records: list[dict], size: int = CHUNK_CHARS) -> list[list[dict]]:
    """Whole records per chunk, so a call that fails or is skipped leaves complete records unread."""
    out, cur, n = [], [], 0
    for r in records:
        c = min(len(r["text"]), PER_RECORD) + 40
        if cur and n + c > size:
            out.append(cur)
            cur, n = [], 0
        cur.append(r)
        n += c
    if cur:
        out.append(cur)
    return out


def worth_reading(parts: list[list[dict]], waited_h: float) -> list[list[dict]]:
    """The pages to read now: the full ones, and the last, unfilled one only when the oldest text on it has waited long enough."""
    if not parts or waited_h >= MAX_WAIT_H or sum(min(len(r["text"]), PER_RECORD) for r in parts[-1]) >= FULL_PAGE:
        return parts
    return parts[:-1]


def _ask(prompt: str, model: str | None) -> str:
    from ops import corpus_review
    from tt_shorts import reader
    return reader.ask(prompt, model=model, max_tokens=1500, json_out=True, schema=corpus_review.PAIRS_SCHEMA,
                      agy_only=True)


def run(since: str | None = None, dry: bool = False, max_calls: int | None = None, model: str | None = None,
        tick: bool = True, state_path: pathlib.Path | None = None, ask=None, now: dt.datetime | None = None) -> dict:
    """One incremental cycle. Returns the report; never raises for an agy failure."""
    from ops import corpus_review
    now = now or _now()
    st = load_state(state_path)
    max_calls = int(max_calls if max_calls is not None else os.environ.get("TT_HOURLY_MAX_CALLS", 2))
    day_cap = int(os.environ.get("TT_HOURLY_DAY_CALLS", 30))
    today = _day(now)
    # Everything up to the watermark was read, so no text has waited longer than this. A window named by hand and a first run are read at once.
    waited = MAX_WAIT_H if since or not st["watermark"] else \
        (now - dt.datetime.strptime(st["watermark"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
    since = since or st["watermark"] or _iso(now - dt.timedelta(hours=1))
    # Re-read a little before the watermark: a row can be written after its timestamp. The keys already read
    # make the overlap free.
    window = _iso(dt.datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
                  - dt.timedelta(minutes=15))
    records, counts, errors = collect(window, now)
    first = not st.get("seeded")
    # First run on this state: summaries of older clusters already exist and the daily run reads them. Treat
    # them as read, so the first hour is the last hour and not three days.
    older = [r for r in records if first and r.get("stamp") and r["stamp"] < window]
    if first and not dry:
        for r in older:
            st["seen"][r["key"]] = today
        st["seeded"] = True
    skip = {r["key"] for r in older}
    fresh = [r for r in records if r["key"] not in st["seen"] and r["key"] not in skip]
    rep: dict = {"since": since, "read": counts, "records": len(fresh), "chars": sum(len(r["text"]) for r in fresh),
                 "source_errors": errors, "calls": 0, "pairs": 0, "accepted": [], "rejected": [],
                 "agy": "not asked", "dry": dry}
    if errors and all(v is None for v in counts.values()):
        rep["error"] = "no source could be read"
        return rep
    parts = chunks_of(fresh)
    rep["chunks"] = len(parts)
    parts = worth_reading(parts, waited)
    if fresh and not parts:
        rep["agy"] = f"waiting for a full page: {rep['chars']} of {FULL_PAGE} characters, {waited:.0f} of {MAX_WAIT_H:g} h"
    if dry:
        rep["would_call"] = min(len(parts), max_calls, max(0, day_cap - st["calls"].get(today, 0)))
        rep["sample"] = [f"{r['kind']}/{r['surface']} {r['ref']}: {r['text'][:60]}" for r in fresh[:5]]
        return rep

    ask = ask or _ask
    pairs: list[dict] = []
    done: list[dict] = []
    failed = False
    for part in parts:
        if rep["calls"] >= max_calls or st["calls"].get(today, 0) >= day_cap:
            rep["agy"] = "budget reached; the rest is read next hour"
            break
        rep["calls"] += 1
        st["calls"][today] = st["calls"].get(today, 0) + 1
        try:
            answer = ask(corpus_review.PROMPT + digest(part), model)
        except Exception as e:  # noqa: BLE001 - agy down is a state, not a crash
            failed = True
            rep["agy"] = f"unavailable: {type(e).__name__}: {str(e)[:100]}"
            break
        got = corpus_review._parse(answer)
        pairs.extend(got)
        done.extend(part)
        rep["agy"] = "answered"
    seen_pairs: set[tuple[str, str]] = set()
    uniq = []
    for p in pairs:
        k = (p["wrong"].casefold(), p["right"].casefold())
        if k not in seen_pairs:
            seen_pairs.add(k)
            uniq.append(p)
    rep["pairs"] = len(uniq)
    text = "\n".join(r["text"] for r in done)
    if uniq:
        rep["accepted"], rep["rejected"] = corpus_review._propose(uniq, text, today)
    for r in done:
        st["seen"][r["key"]] = today
    # The watermark moves only when everything it covers was read; otherwise the unread records are found
    # again next hour because their keys are not in `seen`.
    if not failed and len(done) == len(fresh):
        st["watermark"] = _iso(now)
    rep["failed"] = failed
    rep["read_now"] = len(done)
    if tick and done:
        try:
            from kaeasy import lessons
            idx = pathlib.Path(ATTEST_INDEX)
            idx = idx / "words.tsv" if idx.is_dir() else idx
            out = lessons.tick(attest_path=str(idx))
            v = out.get("verification") or {}
            rep["tick"] = {"attested": len(v.get("attested") or []), "coinage": len(v.get("coinage") or []),
                           "held": len(v.get("held") or []), "promoted": len(out.get("promoted") or [])}
        except Exception as e:  # noqa: BLE001
            rep["tick"] = f"failed: {type(e).__name__}: {str(e)[:100]}"
    save_state(st, state_path, now)
    _count(rep)
    return rep


def _count(rep: dict) -> None:
    try:
        from kaeasy import stats
        stats.record_review("hourly", runs=1, failed_runs=int(bool(rep.get("failed"))), records=rep.get("read_now", 0),
                            chars=rep.get("chars", 0), calls=rep.get("calls", 0), proposed=rep.get("pairs", 0),
                            accepted=len(rep.get("accepted") or []), refused=len(rep.get("rejected") or []))
    except Exception:  # noqa: BLE001 - a counter never breaks the run
        pass


def propose_one(wrong: str, right: str, quote: str, why: str = "", model_name: str = "agy") -> dict:
    """One finding from a person or an agy session, through the same intake as a batch finding."""
    from kaeasy import lessons
    from ops import corpus_review
    pair = {"wrong": wrong.strip(), "right": right.strip(), "why": why.strip(), "quote": quote.strip()}
    ok, reason = corpus_review._acceptable(pair, quote)
    if not ok:
        return {"refused": reason}
    r = lessons.propose(pair["wrong"], pair["right"], "nonword", why=pair["why"], quote=pair["quote"],
                        by="corpus-review", reader=model_name, corpus_key=_day())
    if not r.get("refused"):
        _count({"pairs": 1, "accepted": [r], "rejected": [], "calls": 0, "read_now": 0, "chars": 0})
    return r


def summary_line(rep: dict) -> str:
    if rep.get("error"):
        return f"hourly: ERROR {rep['error']}"
    return (f"hourly: {rep.get('read_now', 0)}/{rep['records']} new records read, {rep['calls']} agy call(s) "
            f"({rep['agy']}), {rep['pairs']} proposed, {len(rep['accepted'])} accepted, {len(rep['rejected'])} refused"
            + (f", {len(rep['source_errors'])} source error(s)" if rep["source_errors"] else "")
            + (" [dry]" if rep["dry"] else ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="hourly incremental language review")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--since", help="UTC ISO time, e.g. 2026-12-17T08:00:00Z (default: the last good run)")
    r.add_argument("--dry", action="store_true")
    r.add_argument("--max-calls", type=int, default=None)
    r.add_argument("--model", default=None)
    r.add_argument("--no-tick", action="store_true")
    r.add_argument("--full", action="store_true", help="print the whole report as JSON")
    p = sub.add_parser("propose")
    p.add_argument("--wrong", required=True)
    p.add_argument("--right", required=True)
    p.add_argument("--quote", required=True, help="the published sentence that carries the wrong form")
    p.add_argument("--why", default="")
    a = ap.parse_args(argv)
    if a.cmd == "propose":
        print(json.dumps(propose_one(a.wrong, a.right, a.quote, a.why), ensure_ascii=False))
        return 0
    lock = None
    if not a.dry:
        try:
            import fcntl
            STATE.parent.mkdir(parents=True, exist_ok=True)
            lock = open(STATE.with_name("hourly.lock"), "w")  # noqa: SIM115 - held until the process exits
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("hourly: another run is in progress; skipping")
            return 0
    rep = run(a.since, a.dry, a.max_calls, a.model, not a.no_tick)
    print(json.dumps(rep, ensure_ascii=False, indent=1) if a.full else summary_line(rep))
    del lock
    return 3 if rep.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
