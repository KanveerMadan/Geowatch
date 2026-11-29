#!/bin/sh
# Round 3 one-shot test chain (PREREGISTRATION_R3.md): freeze -> FREEZE_R3.txt + tag r3-freeze -> build labels and
# features (units | boxes, then 3 FloodNet shards by box, memory guard) -> score ONCE -> STATUS -> commit + push.
# Idempotent; restarts after a crash until R3TEST_DONE exists. Log: ~/.cache/geowatch/flood_round3/run_chain_r3test.log
R="$HOME/gw-floodproto"; L="$HOME/.cache/geowatch/flood_round3"; LOG="$L/run_chain_r3test.log"; DONE="$L/R3TEST_DONE"
F="$R/experiments/flood_round3"
cd "$R" || exit 1
set -a; . "$HOME/geowatch/.env"; set +a
export PYTHONPATH="$R:$HOME/.cache/geowatch/flood_learned/pylib"
PY="$HOME/geowatch/geowatch-env/bin/python"
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
push() { python3 tools/secrets_scan.py --staged >> "$LOG" 2>&1 && git commit -q -m "$1

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && sh tools/safe_push.sh origin exp/flood-round3 >> "$LOG" 2>&1 && log "pushed: $1"; }
guard() {   # pause the highest FloodNet shard below 15 % free memory, resume above 25 %
  while pgrep -f "heldout_r3 build" >/dev/null; do
    free=$(memory_pressure | awk '/free percentage/ {gsub("%","",$5); print $5}')
    if [ -n "$free" ] && [ "$free" -lt 15 ]; then
      for k in 2 1; do P=$(pgrep -f "heldout_r3 build fn $k 3"); [ -z "$P" ] && continue
        [ "$(ps -o state= -p $P | cut -c1)" = "T" ] && continue; kill -STOP $P; log "memguard: ${free}% free, paused fn shard $k"; break; done
    elif [ -n "$free" ] && [ "$free" -gt 25 ]; then
      for k in 1 2; do P=$(pgrep -f "heldout_r3 build fn $k 3"); [ -z "$P" ] && continue
        [ "$(ps -o state= -p $P | cut -c1)" = "T" ] || continue; kill -CONT $P; log "memguard: ${free}% free, resumed fn shard $k"; break; done
    fi
    sleep 30
  done
}
chain() {
  if [ ! -f "$F/results/frozen_r3.json" ]; then
    log "freeze: training the final models"; "$PY" -m experiments.flood_round3.freeze_r3 >> "$L/freeze_r3.log" 2>&1 || { log "freeze FAILED"; return 1; }
  fi
  if ! git rev-parse -q --verify refs/tags/r3-freeze >/dev/null; then
    ( cd "$F" && { echo "Round 3 freeze: the one-shot test runs exactly these files (sha256)."; echo;
      for f in PREREGISTRATION_R3.md RESERVE_CRITERIA_R3.md GFM_DESIGN.md FLOODNET_TEST_DESIGN.md results/reserve_r3.json \
               results/dev_cv_r3.json results/frozen_r3.json heldout_r3.py freeze_r3.py model_r3.py cv_lean.py dev_cv_r3.py \
               labels_r3.py build_r3.py wl_feats.py fine_feats.py sfincs_drain.py rain311.py select_r3.py run/status_test_r3.py; do
        echo "$(shasum -a 256 "$f" | cut -d' ' -f1)  $f"; done
      for p in "$L"/big/frozen_r3/*.pkl; do echo "$(shasum -a 256 "$p" | cut -d' ' -f1)  frozen model $(basename "$p")"; done; } > FREEZE_R3.txt )
    git add "$F/FREEZE_R3.txt" "$F/results/frozen_r3.json" "$F/run/status_test_r3.py" "$F/run/run_chain_r3test.sh"
    push "Round 3 FREEZE: final models and hashes (before any reserve label)" || return 1
    git tag -a r3-freeze -m "Round 3 freeze $(git rev-parse HEAD)" && git push -q origin r3-freeze && log "tagged r3-freeze"
  fi
  if [ ! -f "$F/results/test_r3.json" ]; then
    log "build: units + boxes"
    "$PY" -m experiments.flood_round3.heldout_r3 build units >> "$L/heldout_units.log" 2>&1 &
    "$PY" -m experiments.flood_round3.heldout_r3 build boxes 0 2 >> "$L/heldout_boxes0.log" 2>&1 &
    "$PY" -m experiments.flood_round3.heldout_r3 build boxes 1 2 >> "$L/heldout_boxes1.log" 2>&1 &
    wait; log "build: FloodNet storm x box features (3 shards)"
    for k in 0 1 2; do "$PY" -m experiments.flood_round3.heldout_r3 build fn $k 3 >> "$L/heldout_fn$k.log" 2>&1 & done
    guard & wait
    log "score (once)"; "$PY" -m experiments.flood_round3.heldout_r3 score >> "$L/heldout_score.log" 2>&1 || { log "score FAILED"; return 1; }
  fi
  "$PY" "$F/run/status_test_r3.py" >> "$LOG" 2>&1
  git add "$F/STATUS.md" "$F/results/test_r3.json"
  git diff --cached --quiet || push "Round 3 one-shot held-out test result"
  touch "$DONE"; log "R3 TEST ALL DONE"
}
log "R3 test chain start"
until [ -f "$DONE" ]; do
  ( chain ) || log "chain error; restarting in 10 min"
  [ -f "$DONE" ] || sleep 600
done
