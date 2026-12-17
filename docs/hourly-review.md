# Hourly review, re-verification and gate statistics (KB wave B)

Owner decisions, 2026-12-15: agy checks the published texts every hour and writes what it finds into KAeasy; nothing
goes public without a check by the latest KAeasy; old learned entries are re-verified; only evidence blocks.

| Command | What it does |
|---|---|
| `python -m ops.corpus_hourly run` | read the public texts new since the last good run, ask agy (at most 2 calls a run, 30 a day), propose, verify, compile |
| `python -m ops.corpus_hourly run --dry` | show what would be read and how many calls it would take; no agy call, no state change |
| `python -m ops.corpus_hourly propose --wrong W --right R --quote "sentence" --why "..."` | the tool for an agy session that found one defect by hand: same intake as a batch finding |
| `python -m ops.reverify [--dry] [--force] [--online]` | re-check shadow, enforced and canon lessons against the word index and the official lists |
| `python -m kaeasy.stats weekly` | the weekly summary in Georgian (per channel: checked, fixed, held; per lane: read, proposed, accepted) |

What the hourly run reads: cluster summaries (by cluster age, because the summary writers never touch
`last_updated_at`), story threads and topics, analysis pieces, the titles the Telegram and Facebook news lanes posted,
and today's and yesterday's `caption`, `reel` and `card` corpus records. A source that fails is reported and skipped.

agy is never waited for: `agy_only` is on, so there is no writer fallback; an agy that answers nothing is a counted failed
run, the watermark stays, nothing is marked read, and the exit code is 0. State is `<corpus>/hourly_state.json`.

`tt_shorts.social_copy.guard` counts every decision (pass, fixed, held, error) per channel in KAeasy's `stats.sqlite`.
The channel is the `channel=` argument, else the name of the running script (see `kaeasy/stats.py`).

## Antigravity budget (2026-12-17)

Every review runs on Gemini 4 Neon (High) through `agy`; the video proofreading uses the same weekly Gemini allowance and
falls back to Claude Sonnet in agy. Two rules keep the week from running dry:
- `kb_hourly.sh` reads `agy usage` and skips the hour only when the Gemini week is used up (owner decision 2026-12-17:
  use Antigravity while it lasts, the week renews and KAeasy needs it less as it grows). A skipped hour loses nothing:
  unread texts stay unseen and a later run reads them; the video proofreading falls back to Claude Sonnet in agy.
- The daily review (`ops.corpus_review`) skips every text the hourly review already read (`corpus.hourly_key`, the
  hourly state's `seen`), so it reads the outlets' headlines and only what the hourly run left: 2026-12-16 went from
  209k characters (9 calls) to 111k (5). `--include-hourly` reads everything again.
