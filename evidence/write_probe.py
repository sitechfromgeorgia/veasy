"""Run the writer on one cluster with every pass recorded: what each pass answered, which rules failed, and the story
that was left when it gave up. Free models only; no queue, no voice, no render, no post.

    VEASY_HOME=/root/sitech/scratch/wp-vl-home .venv/bin/python evidence/write_probe.py <ref> <out.json>
"""
import json
import os
import sys
import time

WT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WT)
os.environ.setdefault("TT_PROOFREAD", "0")  # this probe is about the writer's checks; the proof renders run the gate
from tt_shorts import engine, failures, normalise, writer  # noqa: E402

ref, out = sys.argv[1], sys.argv[2]
passes, last = [], {}
real_record, real_norm = failures.record, normalise.normalise


def record(brand, stage, problems, rule=None):
    if stage == "write":
        passes.append({"t": round(time.time() - t0, 1), "problems": list(problems)})
    return real_record(brand, stage, problems, rule) if rule else real_record(brand, stage, problems)


def norm(story, articles=(), ctx=None, rounds=5):
    res = real_norm(story, articles, ctx, rounds)
    last["story"] = res.story
    return res


failures.record = record
normalise.normalise = norm
t0 = time.time()
rec = {"ref": ref}
try:
    r = engine.write_story("tbilisi-today", ref, "tbilisi-today")
    rec.update(outcome="written", problems=r["problems"], scenes=r["scenes"], story=r["story"])
except Exception as e:  # noqa: BLE001
    rec.update(outcome=type(e).__name__, error=str(e)[:400], draft=last.get("story"))
rec.update(seconds=round(time.time() - t0, 1), failed_passes=passes)
json.dump(rec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(ref, rec["outcome"], rec["seconds"], "s;", len(passes), "failed passes")
