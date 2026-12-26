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

## Antigravity budget (2026-12-26)

The owner's Gemini week is shared by these reviews, by the final editor of the videos (`tt_shorts/editor.py`) and by the critic and the covers of the
tbilisi.today dossier. In the week of 20 December it was empty after three and a half days. What keeps it for seven:
- **No tools.** A structured question goes to our own agent `reader` (`tt_shorts/reader.py` writes its file): 4,900 tokens in instead of 18,300 for a
  script, and no shell stands behind the texts that are read.
- **Medium is the everyday reader.** On ten scripts it made the corrections of high for 7,600 tokens of answer instead of 18,600; over a day of texts it
  found 12 of 13 words. Low let calques through. High reads a script only when the checks refused the first edit (`proofread.HARD_MODEL`).
- **Full pages.** The hourly run waits until a page (18,000 characters) is full or something has waited four hours (`FULL_PAGE`, `MAX_WAIT_H`): the model
  thinks as long over a short page as over a full one. A waiting text is not marked read, nothing is lost. The timer stays hourly.
- **KAeasy's share is kept.** The videos and the dossier leave Gemini when the week holds no more than 3% for each day until it renews
  (`ops/profile-scripts/agy_model.sh` in the tbilisi.today repo, installed in the profile's `scripts/`); the videos then ask Claude Sonnet in agy, then Haiku.
- The daily review (`ops.corpus_review`) skips every text the hourly review already read (`corpus.hourly_key`, the
  hourly state's `seen`), so it reads the outlets' headlines and only what the hourly run left. `--include-hourly` reads everything again.

`python3 runtime/ops/agy_week.py` in the tbilisi.today repo says what is left, whether the pace lasts and who read how much; the watchdog of the server puts
a week that will not last on the list of open problems.
