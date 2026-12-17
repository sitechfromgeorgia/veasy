#!/bin/bash
# The tick's own steps against a scratch VEASY_HOME (a copy of the live queue): queue run -> tick line. No posting.
set -uo pipefail
cd /root/sitech/scratch/wp-vl-veasy
set -a; . /root/.hermes/profiles/tbilisi/.env; set +a
export VEASY_HOME=/root/sitech/scratch/wp-vl-home
export SHORTS_KAEASY_LEARN=0          # the proof must not teach the shared KAeasy memory
export TT_PROOFREAD_MODEL=claude-sonnet-5-5-high   # spare the Gemini week (4% left); the policy's own fallback model
export TT_QUEUE_PARALLEL=1 TT_REPAIR_SCENES=1
PY=/root/.hermes/shared-plugins/veasy/.venv/bin/python
OUT=evidence/proof
echo "HOME='${HOME:-}'  (empty = the systemd condition)" | tee $OUT/env2.txt
date -u +%FT%TZ | tee -a $OUT/env2.txt
$PY -m tt_shorts.engine queue run --max 1 > $OUT/queue-run2.json 2> $OUT/queue-run2.err
echo "queue run exit $?" | tee -a $OUT/env2.txt
$PY -m ops.tick_log --run $OUT/queue-run2.json --telegram "telegram: 0 posted (proof run, nothing is posted)" --since "$(date -u +%FT%TZ)" --fb-ledger /nonexistent | tee $OUT/tick-line2.txt
date -u +%FT%TZ | tee -a $OUT/env2.txt
