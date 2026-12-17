"""tbilisi.today: story clusters (the same event in several outlets) from its D1 database, read-only.

Needs CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN (D1 read) and TT_D1_DATABASE_ID. `candidates()` is the daily
selection: 4+ outlets, fresh, category caps, sensitive stories skipped, no repeats (`seen`).
"""
import json
import os
import urllib.parse
import urllib.request

from tt_shorts import news_check

CAPS = {"politics": 14, "world": 9, "economy": 7, "general": 9, "crime": 4}
DEFAULT_CAP = 3
CLUSTER_SQL = """SELECT sc.id, sc.headline, sc.source_count, sc.article_count, sc.created_at,
       COALESCE((SELECT a.category FROM articles a WHERE a.cluster_id = sc.id AND a.category IS NOT NULL
                 GROUP BY a.category ORDER BY count(*) DESC LIMIT 1), 'general') AS category
  FROM story_clusters sc"""


def _env(name):
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


CF_API = "https://api.cloudflare.com/client/v4"
PROFILE_ENV = "/root/.hermes/profiles/tbilisi/.env"


def d1_base():
    """D1 REST base URL. Since the 2026-12-16 cutover tbilisi.today's database lives on the VPS and tt-core serves the
    same REST shape on loopback (TT_D1_API_BASE, from the process env or the tbilisi profile .env). The Cloudflare D1
    is frozen history: reading it made every tick from 2026-12-16 20:14 answer "no_candidates" and post nothing.
    The Cloudflare API stays the fallback only when no base is configured anywhere."""
    v = os.environ.get("TT_D1_API_BASE", "").strip()
    if not v:
        try:
            for ln in open(os.environ.get("TT_PROFILE_ENV", PROFILE_ENV), encoding="utf-8"):
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:].strip()
                if ln.startswith("TT_D1_API_BASE="):
                    v = ln.split("=", 1)[1].strip().strip("'\"")
        except OSError:
            pass
    return (v or CF_API).rstrip("/")


def d1(sql, params=None):
    acct, tok, db = _env("CLOUDFLARE_ACCOUNT_ID"), _env("CLOUDFLARE_API_TOKEN"), _env("TT_D1_DATABASE_ID")
    body = {"sql": sql}
    if params:
        body["params"] = params
    base = d1_base()
    req = urllib.request.Request(f"{base}/accounts/{acct}/d1/database/{db}/query",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    # the loopback shim must never go through an HTTP proxy from the environment
    local = urllib.parse.urlsplit(base).hostname in ("127.0.0.1", "localhost", "::1")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local else urllib.request.build_opener()
    with opener.open(req, timeout=90) as r:
        data = json.load(r)
    if not data.get("success"):
        raise RuntimeError(f"D1: {data.get('errors')}")
    return data["result"][0]["results"]


def payload(cluster):
    arts = d1("""SELECT a.title, COALESCE(a.content_text, '') AS body, COALESCE(s.name_ka, a.source_slug) AS outlet
                   FROM articles a LEFT JOIN sources s ON s.slug = a.source_slug
                  WHERE a.cluster_id = ?1 AND length(COALESCE(a.content_text, '')) > 400
                  ORDER BY length(a.content_text) DESC LIMIT 3""", [cluster["id"]])
    outlets = []
    for a in arts:
        if a["outlet"] not in outlets:
            outlets.append(a["outlet"])
    return {"cluster": {**cluster, "sources": outlets}, "articles": [f"{a['title']}\n{a['body']}" for a in arts]}


def members(cluster_id, limit=30):
    """Every member article of a cluster that has a text: [{"outlet", "text"}] (the agree rubric counts across all of
    them, not only the three the writer reads)."""
    rows = d1("""SELECT a.title, COALESCE(a.content_text, '') AS body, COALESCE(s.name_ka, a.source_slug) AS outlet
                   FROM articles a LEFT JOIN sources s ON s.slug = a.source_slug
                  WHERE a.cluster_id = ?1 AND length(COALESCE(a.content_text, '')) > 200
                  ORDER BY a.id LIMIT ?2""", [int(cluster_id), int(limit)])
    return [{"outlet": r["outlet"], "text": f"{r['title']}\n{r['body']}"} for r in rows]


def recent(hours=30):
    """The clusters of the last hours with 3+ outlets, unfiltered (ops/daily.py --rubrics looks for ones that grew)."""
    return d1(CLUSTER_SQL + " WHERE sc.created_at >= datetime('now', ?1) AND sc.source_count >= 3", [f"-{hours} hours"])


def fetch(ref):
    rows = d1(CLUSTER_SQL + " WHERE sc.id = ?1", [int(ref)])
    if not rows:
        raise ValueError(f"no cluster {ref}")
    return payload(rows[0])


def candidates(hours=30, limit=10, seen=(), scores=None):
    rows = d1(CLUSTER_SQL + " WHERE sc.created_at >= datetime('now', ?1) AND sc.source_count >= 3 ORDER BY sc.created_at DESC",
              [f"-{hours} hours"])
    sig = scores or {}
    rows.sort(key=lambda r: (sig.get(str(r["id"]), 0) + r["source_count"] * 2), reverse=True)
    picked, per_cat, seen = [], {}, {str(s) for s in seen}
    for r in rows:
        if str(r["id"]) in seen or news_check.sensitive([r["headline"]]):
            continue
        cap = CAPS.get(r["category"], DEFAULT_CAP)
        if per_cat.get(r["category"], 0) >= cap:
            continue
        if len(picked) >= limit:
            break
        per_cat[r["category"]] = per_cat.get(r["category"], 0) + 1
        picked.append(r)
    return picked
