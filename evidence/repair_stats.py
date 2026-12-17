"""Read-only: how many writer passes failed before each story's outcome (written / failed / held), 2026-12-14T20 on.

The repair path (writer.write: the first pass, then up to 4 repairs) records every failed pass in the failures table
(stage 'write', one row per rule, one timestamp per pass) and logs one event per story: `written` or `error`.
Passes failed before an outcome = distinct pass timestamps between the previous outcome and this one (the queue runs
one story at a time). TT_REPAIR_SCENES is read nowhere in the code any more (git log -S: c8a76b8 added it, 4e02cef
moved the scene repair into normalise.py), so what the tick's `export TT_REPAIR_SCENES=1` switched on is always on.

    .venv/bin/python evidence/repair_stats.py [veasy-data-dir]
"""
import collections
import json
import re
import sqlite3
import sys

DATA = sys.argv[1] if len(sys.argv) > 1 else "/root/.hermes/shared-plugins/veasy/data"
SINCE = "2026-12-14T20"
con = sqlite3.connect(f"file:{DATA}/veasy.db?mode=ro", uri=True)
fails = [r[0] for r in con.execute("select ts from failures where stage='write' and ts>=? order by ts", (SINCE,))]
ev = []
for day in ("2026-12-15", "2026-12-16", "2026-12-17"):
    for line in open(f"{DATA}/logs/{day}.jsonl"):
        r = json.loads(line)
        if r["event"] in ("written", "error", "failed"):
            ev.append(r)
ev.sort(key=lambda r: r["ts"])
outcomes = []
for r in ev:
    if r["event"] == "written":
        outcomes.append(("written, checks passed" if not r["problems"] else "written, failed structure check", r["ts"]))
    elif r["event"] == "error":
        outcomes.append((f"error: {r['kind']}", r["ts"]))
prev, passes = "2026-12-14T20:00:00", collections.defaultdict(list)
for kind, ts in sorted(outcomes, key=lambda x: x[1]):
    passes[kind].append(len({f for f in fails if prev < f <= ts}))
    prev = ts
print(f"story outcomes since {SINCE}: {sum(len(v) for v in passes.values())}\n")
print("outcome | stories | failed passes before it (value: stories)\n--- | --- | ---")
for k, v in passes.items():
    print(f"{k} | {len(v)} | {dict(sorted(collections.Counter(v).items()))}")
saved = sum(1 for n in passes["written, checks passed"] if n >= 1)
lost = len(passes["error: content"])
print(f"\nstories whose FIRST pass failed and were saved by a repair: {saved}; lost after every pass: {lost} "
      f"-> a repair saves {saved}/{saved + lost} = {100 * saved / max(1, saved + lost):.0f}%")
print("saved ones used exactly this many repairs:", sorted(n for n in passes["written, checks passed"] if n >= 1))
rules = collections.Counter()
for (m,) in con.execute("select message from failures where stage='write' and ts>=?", (SINCE,)):
    key = ("motion still" if m.startswith("motion still") else "draw: ..." if m.startswith("draw:") else
           m.split(":")[0] if re.match(r"^(K\d+|N\d+|KE)\b", m) else
           "structure/other: " + re.sub(r"\d+(\.\d+)?", "N", m)[:40])
    rules[key] += 1
print("\nfailed write passes by rule (one row per rule per pass):")
for k, n in rules.most_common(12):
    print(f"  {n:4d}  {k}")
