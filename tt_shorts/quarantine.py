"""The quarantine ledger: Georgian text that was about to go public and was held instead.

One JSON line per held text, appended to `$KAEASY_QUARANTINE_PATH` (default
`/root/.hermes/shared-knowledge/kaeasy/quarantine.jsonl`, beside KAeasy's other learned data):

    {ts, path, ref, surface, text, reasons, kaeasy_version}

    path             the lane that held it: fb_news, tg_news, facebook_top, telegram_top, site_summary
    ref              the item's id in that lane (cluster id, job id)
    surface          where it would have appeared: facebook, telegram, site
    text             the text after `ka_fix`, which is what would have been published
    reasons          the blocking findings, one short string each ("dash: ... snippet ...")
    kaeasy_version   plugin.yaml version and git commit of the KAeasy that judged it

A lane that re-evaluates the same item every run must not fill the file: `record` appends nothing when the
same (path, ref, text) is already there, and says so by returning False. Stdlib only, so the host scripts
that have no veasy dependencies (tg_news, summary_extractive) can use it through `tt_shorts`.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import re

DEFAULT_PATH = "/root/.hermes/shared-knowledge/kaeasy/quarantine.jsonl"
_SEEN_TAIL = 400_000  # bytes of the file read back for the duplicate check


def path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("KAEASY_QUARANTINE_PATH") or DEFAULT_PATH)


def _digest(lane: str, ref, text: str) -> str:
    return hashlib.sha256(f"{lane}\x00{ref}\x00{text}".encode("utf-8")).hexdigest()


def _already(p: pathlib.Path, want: str) -> bool:
    try:
        size = p.stat().st_size
        with open(p, "rb") as f:
            f.seek(max(0, size - _SEEN_TAIL))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return False
    for line in tail.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and _digest(str(r.get("path")), r.get("ref"), str(r.get("text"))) == want:
            return True
    return False


def record(lane: str, ref, surface: str, text: str, reasons: list[str], kaeasy_version: str | None = None) -> bool:
    """Append one record. True when a line was written, False when the same item was already held."""
    p = path()
    ref = str(ref) if ref is not None else None
    if _already(p, _digest(lane, ref, text)):
        return False
    rec = {"ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "path": lane, "ref": ref,
           "surface": surface, "text": text, "reasons": list(reasons), "kaeasy_version": kaeasy_version}
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def hold(blocked, lane: str, ref, surface: str) -> bool:
    """Quarantine what a guard refused (`social_copy.Blocked`). Same return as `record`."""
    return record(lane, ref, surface, blocked.text, blocked.reasons, blocked.version)


def kaeasy_version(module_file: str | None) -> str | None:
    """'0.7.2+db1bf6d': plugin.yaml's version and the clone's git commit, from the folder of an imported
    kaeasy module. None when it cannot be read; a missing version must never stop a hold being recorded."""
    if not module_file:
        return None
    d = pathlib.Path(module_file).resolve().parent
    v = "unknown"
    try:
        m = re.search(r"^version:\s*(\S+)", (d / "plugin.yaml").read_text(encoding="utf-8"), re.M)
        v = m.group(1) if m else v
    except OSError:
        pass
    try:
        head = (d / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        sha = (d / ".git" / head[5:]).read_text(encoding="utf-8").strip() if head.startswith("ref: ") else head
        v += f"+{sha[:7]}"
    except OSError:
        pass
    return v
