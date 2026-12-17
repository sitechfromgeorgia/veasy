"""Read-only: every failed, held and never-attempted job since 2026-12-15 06:00Z, with the failing step and the cause.

    /root/.hermes/shared-plugins/veasy/.venv/bin/python evidence/diagnose.py [/path/to/veasy.db] > evidence/diagnosis-tables.md
Opens the database read-only (mode=ro): it never writes to the live queue."""
import collections
import datetime as dt
import re
import sqlite3
import sys

DB = sys.argv[1] if len(sys.argv) > 1 else "/root/.hermes/shared-plugins/veasy/data/veasy.db"
SINCE = "2026-12-15T06:00:00"
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
NOW = dt.datetime(2026, 12, 17, 18, 0, 0, tzinfo=dt.timezone.utc)  # the moment the queue was measured (22:00 +04)

CAUSES = [  # (cause, step, test on the error text)
    ("agy answered nothing: $HOME unset under systemd (proofread held)", "write > proofread", r"no agy backend answered"),
    ("writer HTTP 429 + NVIDIA fallback failed (timeout/429/503)", "write > model call", r"writer model failed"),
    ("malformed story JSON read as its say-map: no scenes", "write > parse", r"first scene must be a hook"),
    ("style 'flap' in the crime family", "write > checks", r"style 'flap'"),
    ("motion still: a scene stands still > 5 s (too few scenes for the narration)", "write > checks", r"motion still"),
    ("N5 sensitive story (minor), found after 5 model calls", "write > checks", r"N5: sensitive"),
    ("on-screen text longer than the slot (items/titles/labels)", "write > checks", r"characters, at most"),
    ("Georgian/number rules: K12 K14 K16 K17 K20 KE N2 (quotes, Latin letters, numbers not in the sources)", "write > checks",
     r"\b(K12|K14|K16|K17|K20|KE|N2|K2):"),
    ("layout probe after render (text past its box) + length below the window", "render > qa", r"probe overflow"),
]


def cause(row):
    text = (row["error"] or "")
    for name, step, rx in CAUSES:
        if re.search(rx, text):
            return name, step
    return "other: " + text[:60], "?"


rows = con.execute("select * from jobs where created>=? order by created", (SINCE,)).fetchall()
print(f"# Jobs created since {SINCE}Z: {len(rows)}\n")
print("state | n\n--- | ---")
for k, n in collections.Counter(r["state"] for r in rows).most_common():
    print(f"{k} | {n}")

print("\n## failed + held, one line each\n")
print("job | ref | state | attempts | step | cause | last update\n--- | --- | --- | --- | --- | --- | ---")
tally = collections.Counter()
for r in rows:
    if r["state"] in ("failed", "held"):
        name, step = cause(r)
        tally[name] += 1
        print(f"{r['id']} | {r['ref']} | {r['state']}/{r['error_class']} | {r['attempts']} | {step} | {name} | {r['updated'][:16]}")
print("\n## causes of the failed and held jobs\n")
print("cause | jobs\n--- | ---")
for name, n in tally.most_common():
    print(f"{name} | {n}")

print("\n## queued, never attempted (attempts = 0)\n")
q = [r for r in rows if r["state"] == "queued" and (r["attempts"] or 0) == 0]
age = lambda r: (NOW - dt.datetime.fromisoformat(r["created"])).total_seconds() / 3600  # noqa: E731
stale = [r for r in q if age(r) > 18]
print(f"never attempted: {len(q)}; older than 18 h at measurement: {len(stale)}; fresh: {len(q) - len(stale)}")
print("\nbatch (queued at) | jobs still never attempted | priorities\n--- | --- | ---")
by = collections.defaultdict(list)
for r in q:
    by[r["created"][:13]].append(r["priority"])
for k in sorted(by):
    print(f"{k}h | {len(by[k])} | {sorted(by[k], reverse=True)}")
claim_old = sorted(q, key=lambda r: (-r["priority"], r["created"]))[:6]
print("\nthe next 6 the OLD claim order (priority desc, oldest first) would have taken:")
for r in claim_old:
    print(f"- {r['id']} ref {r['ref']} priority {r['priority']} queued {r['created'][:16]}Z ({age(r):.0f} h old)")
claim_new = sorted(q, key=lambda r: (-r["priority"], r["created"]), reverse=False)
fresh = sorted([r for r in q if age(r) <= 18], key=lambda r: (-r["priority"], r["created"]), reverse=False)
print(f"\nattempted jobs since the window: {sum(1 for r in rows if (r['attempts'] or 0) > 0)}; attempts in total: "
      f"{sum(r['attempts'] or 0 for r in rows)}; ticks in the window: about {int((NOW - dt.datetime.fromisoformat(SINCE + '+00:00')).total_seconds() // 7200)}")
