"""Re-verify the lessons KAeasy has learned against evidence, and log what changed.

The owner, 2026-12-15: old learned entries are re-verified, and a rule blocks only with evidence (what Georgian
newsrooms actually write, or the official lists), everything else is a warning.

    python -m ops.reverify               # every lesson not checked in the last 7 days
    python -m ops.reverify --dry         # decide and print, change nothing
    python -m ops.reverify --force       # check all of them again
    python -m ops.reverify --online      # also ask ka.wiktionary about enforced words (weak, demote-only)

The decisions are `kaeasy.lessons.reverify`: a wrong form attested in human text, or a word on the official lists,
is removed (an enforced lesson is retired, a shadow one rejected); a rare or unsupported enforced lesson goes back
to a warning; a supported one is stamped. Every decision is appended to `reverify.jsonl` beside the lessons log.
The word index is the one `ops.attest_index` builds from published articles.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tt_shorts import corpus  # noqa: E402

WIKI = "https://ka.wiktionary.org/w/api.php"
NOT_A_HEADWORD = ("არასწორი", "შეცდომ")


def index_path() -> str:
    p = pathlib.Path(os.environ.get("TT_ATTEST_PATH") or (corpus.CORPUS / "attest"))
    return str(p / "words.tsv" if p.is_dir() else p)


def wiktionary(word: str, fetch=None) -> dict | None:
    """{"listed": True, "source": ...} when ka.wiktionary has a page for the word that does not call it wrong.
    None when it has none or cannot be reached. Weak evidence: the caller only ever demotes on it."""
    q = urllib.parse.urlencode({"action": "query", "titles": word, "prop": "revisions", "rvprop": "content",
                                "rvslots": "main", "format": "json", "formatversion": "2"})
    try:
        if fetch is not None:
            data = fetch(q)
        else:
            req = urllib.request.Request(f"{WIKI}?{q}", headers={"User-Agent": "kaeasy-reverify/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
        page = (data.get("query") or {}).get("pages", [{}])[0]
        if page.get("missing"):
            return None
        text = json.dumps(page.get("revisions") or "", ensure_ascii=False)
        if any(m in text for m in NOT_A_HEADWORD):
            return None
        return {"listed": True, "source": "ka.wiktionary"}
    except Exception:  # noqa: BLE001 - an unreachable dictionary is no evidence
        return None


def run(dry: bool = False, force: bool = False, online: bool = False, index: str | None = None) -> dict:
    from kaeasy import lessons
    idx = lessons.load_attest(index or index_path())
    out = lessons.reverify(idx, dry=dry, force=force, external=wiktionary if online else None)
    if not dry:
        try:
            from kaeasy import stats
            stats.record_review("reverify", runs=1, failed_runs=int(bool(out.get("error"))),
                                records=out.get("checked", 0), confirmed=len(out["confirmed"]),
                                demoted=len(out["demoted"]), retired=len(out["retired"]) + len(out["rejected"]))
        except Exception:  # noqa: BLE001
            pass
    return out


def summary_line(out: dict) -> str:
    if out.get("error"):
        return f"reverify: ERROR {out['error']}"
    return (f"reverify: {out['checked']} checked, {len(out['confirmed'])} confirmed, {len(out['demoted'])} back to "
            f"warning, {len(out['retired'])} retired, {len(out['rejected'])} rejected, {len(out['flagged'])} flagged, "
            f"{len(out['unverifiable'])} unverifiable, {out['skipped_recent']} checked recently" + (" [dry]" if out["dry"] else ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="re-verify learned lessons against evidence")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args(argv)
    out = run(a.dry, a.force, a.online)
    print(json.dumps(out, ensure_ascii=False, indent=1) if a.full else summary_line(out))
    return 3 if out.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
