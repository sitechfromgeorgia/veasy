"""The human side of the daily corpus review: a summary line and a `.md` built from `<day>.json`.

Until 2026-12-15 `corpus_review.sh` redirected the review's stdout, truncated to 4000 characters, into
`<day>.propose.json` and then `json.loads` that file. On 7 of 27 days the cut landed inside the JSON, the
parse raised, the script went on to `=== done ===` and systemd called it a success, with no report. The
review's real data is `data/corpus/reports/<day>.json`, which Python writes in full. This module reads that
file and nothing else, and it never produces a success artifact for a day that was not reviewed:

    python -m ops.corpus_report --day 2026-12-14 [--since <epoch>]   # summary line + <day>.md, exit 0
    python -m ops.corpus_report --budget SCRIPT UNIT                  # inner timeouts vs TimeoutStartSec

Exit 3 (the review's own "the day was not read") when the report is missing, unparseable, empty, older than
the run that should have written it, or says the reader failed. No `.md` is written then.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys

NOT_REVIEWED = 3


class ReportError(Exception):
    """The day has no usable report. The message is the reason a human reads in the journal."""


def reports_dir() -> pathlib.Path:
    from tt_shorts import corpus
    return corpus.CORPUS / "reports"


def load(day: str, reports: pathlib.Path | None = None, since: float | None = None) -> dict:
    """The day's report, or ReportError. Never returns an empty or half-read report as if it were a day."""
    p = (reports or reports_dir()) / f"{day}.json"
    try:
        st = p.stat()
    except OSError:
        raise ReportError(f"no report for {day}: {p} does not exist") from None
    if since is not None and st.st_mtime < since:
        raise ReportError(f"{p} is older than this run: the review wrote nothing for {day}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ReportError(f"unparseable report {p}: {type(e).__name__}: {str(e)[:120]}") from None
    if not isinstance(data, dict) or not data:
        raise ReportError(f"empty report {p}")
    if data.get("error"):
        raise ReportError(str(data["error"]))
    records, chunks, failed = data.get("records"), data.get("chunks"), data.get("chunk_failures") or 0
    if not isinstance(records, int) or records <= 0:
        raise ReportError(f"empty report {p}: no records were read")
    # A day whose every record the hourly review had already read needs no call: that report says so itself.
    all_read_hourly = data.get("skipped_hourly") == records and chunks == 0
    if not all_read_hourly and (not isinstance(chunks, int) or chunks <= 0 or failed >= chunks):
        raise ReportError(f"report {p} read no chunk ({chunks} chunks, {failed} failed)")
    return data


def summary_line(d: dict) -> str:
    return (f"review: {d.get('records', 0)} records, {len(d.get('accepted') or [])} proposed, "
            f"{len(d.get('rejected') or [])} refused, reader={d.get('reader', '?')}, "
            f"pairs={d.get('pairs', 0)}, chunks={d.get('chunks', 0)}/{d.get('chunk_failures', 0)} failed")


def markdown(day: str, d: dict) -> str:
    lines = [f"# {day}", "", f"- records read: {d.get('records', 0)}"]
    acc = d.get("accepted") or []
    lines.append(f"- proposed: {len(acc)}")
    for a in acc:
        lines.append(f"  - `{a.get('wrong')}` -> `{a.get('right')}` ({a.get('id')}, {a.get('state')})")
    rej = d.get("rejected") or []
    if rej:
        lines.append(f"- refused at intake: {len(rej)}")
        for r in rej[:8]:
            lines.append(f"  - `{r.get('wrong')}`: {r.get('rejected')}")
    lines += ["", "A candidate is a warning (learned_hint) only until it has fired clean for three days",
              "and the circuit breaker is closed; the tick compiles the table the gate reads."]
    return "\n".join(lines) + "\n"


def write_md(day: str, d: dict, reports: pathlib.Path | None = None) -> pathlib.Path:
    out = (reports or reports_dir()) / f"{day}.md"
    tmp = out.with_suffix(".md.tmp")
    tmp.write_text(markdown(day, d), encoding="utf-8")
    tmp.replace(out)
    return out


def run(day: str, since: float | None = None, reports: pathlib.Path | None = None) -> pathlib.Path:
    """Summary to stdout and the `.md` on disk, or ReportError."""
    d = load(day, reports, since)
    print(summary_line(d))
    return write_md(day, d, reports)


def inner_budget(script_text: str) -> int:
    """Seconds the script allows its steps: the sum of every `timeout N` outside comments."""
    code = "\n".join(ln for ln in script_text.splitlines() if not ln.lstrip().startswith("#"))
    return sum(int(n) for n in re.findall(r"(?<![\w-])timeout\s+(\d+)\b", code))


def unit_timeout(unit_text: str) -> int | None:
    m = re.search(r"^\s*TimeoutStartSec\s*=\s*(\d+)\s*(s|sec|min|m)?\s*$", unit_text, re.M)
    if not m:
        return None
    return int(m.group(1)) * (60 if m.group(2) in ("min", "m") else 1)


def budget_problem(script_text: str, unit_text: str) -> str | None:
    """None when the unit outlives the script's own budgets; else why not. A unit that is tighter than the
    steps inside it kills the run silently (8 of 27 days, systemd 'timed out' after 1200 s)."""
    need, have = inner_budget(script_text), unit_timeout(unit_text)
    if have is None:
        return "the unit has no TimeoutStartSec"
    if have < need:
        return f"TimeoutStartSec={have} is below the inner budgets ({need} s): systemd would kill the run"
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="summary and .md for one reviewed day, built from <day>.json")
    ap.add_argument("--day")
    ap.add_argument("--since", type=float, default=None,
                    help="epoch seconds: the report must have been written after this (the run's start)")
    ap.add_argument("--reports", default=None, help="reports directory (tests)")
    ap.add_argument("--budget", nargs=2, metavar=("SCRIPT", "UNIT"),
                    help="check TimeoutStartSec of UNIT against the timeouts inside SCRIPT")
    a = ap.parse_args(argv)
    if a.budget:
        s, u = (pathlib.Path(x).read_text(encoding="utf-8") for x in a.budget)
        why = budget_problem(s, u)
        print(why or f"ok: inner budgets {inner_budget(s)} s <= TimeoutStartSec {unit_timeout(u)} s")
        return 1 if why else 0
    if not a.day:
        ap.error("--day is required")
    try:
        path = run(a.day, a.since, pathlib.Path(a.reports) if a.reports else None)
    except ReportError as e:
        print(f"report: {a.day} NOT REVIEWED: {e}", file=sys.stderr)
        return NOT_REVIEWED
    print(f"report: {path}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())
