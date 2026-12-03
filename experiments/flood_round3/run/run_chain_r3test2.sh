#!/bin/sh
# R42: replaces run_chain_r3test.sh from its FloodNet step on. Compute only; frozen code unchanged.
# One worker at a time (sfincs_io: "one SFINCS job at a time"): shards 0,1,2 of 3 in turn, so logs and try counts are the
# frozen harness's own. Passes repeat until every item is done or has 3 tries. Kills a worker silent for 3 h (EE reads
# have no timeout). Works only on mains power and with > 16 GB free disk. Scores once, then STATUS, commit, push.
R="$HOME/gw-floodproto"; L="$HOME/.cache/geowatch/flood_round3"; LOG="$L/run_chain_r3test.log"; DONE="$L/R3TEST_DONE"
F="$R/experiments/flood_round3"; C="$L/sfincs_drain"
cd "$R" || exit 1
mkdir "$L/r3test2.lock" 2>/dev/null || { P=$(cat "$L/r3test2.lock/pid" 2>/dev/null); kill -0 "$P" 2>/dev/null && exit 0; }
echo $$ > "$L/r3test2.lock/pid"
set -a; . "$HOME/geowatch/.env"; set +a
export PYTHONPATH="$R:$HOME/.cache/geowatch/flood_learned/pylib"
PY="$HOME/geowatch/geowatch-env/bin/python"
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
ready() { pmset -g batt | grep -q "AC Power" && [ "$(df -g "$HOME" | awk 'NR==2{print $4}')" -gt 16 ]; }
wait_ready() { ready && return; log "waiting: needs mains power and > 16 GB free disk"; until ready; do sleep 60; done; log "ready again"; }
clean() {   # leftovers of a killed worker: its own containers (by mount), and truncated feature files moved aside
  for c in $(docker ps -q --filter name=sfincs- 2>/dev/null); do
    docker inspect -f '{{range .Mounts}}{{.Source}}{{end}}' "$c" | grep -q "flood_round3/sfincs_drain/runs" && docker rm -f "$c" >/dev/null; done
  "$PY" - <<'PYEOF' >> "$LOG" 2>&1
import glob, os, zipfile
B = os.path.expanduser("~/.cache/geowatch/flood_round3")
for f in glob.glob(B + "/sfincs_drain/r3fn_*.npz") + glob.glob(B + "/**/r3fn_*__drain.npz", recursive=True) + glob.glob(B + "/**/r3fn_*_nyc_b??_??.npz", recursive=True):
    if os.path.exists(f) and not zipfile.is_zipfile(f):
        os.rename(f, f + ".truncated"); print("moved aside truncated", os.path.basename(f))
PYEOF
}
worker() {  # $1 = stage args, $2 = log file
  wait_ready; "$PY" -m experiments.flood_round3.heldout_r3 build $1 >> "$2" 2>&1 & P=$!
  while kill -0 $P 2>/dev/null; do sleep 60
    if [ -z "$(find "$2" "$C" -maxdepth 1 -newermt "$(date -v-3H '+%F %T')" 2>/dev/null | head -1)" ]; then log "watchdog: '$1' silent 3 h, killed"; kill -9 $P; fi
    ready || { log "power/disk: stopping '$1'"; kill -9 $P 2>/dev/null; }
  done; wait $P 2>/dev/null; clean
}
pending() { "$PY" - <<'PYEOF'
import json, os
from experiments.flood_round3 import heldout_r3 as H
res = json.load(open(H.RESERVE)); lg = {}
for f in sorted(os.listdir(H.D.BIG)):
    if f.startswith("heldout_r3_log") and f.endswith(".json"): lg.update(json.load(open(os.path.join(H.D.BIG, f))))
keys = [u["unit"] for u in res["units"]] + [f"fn:{s['peak_day']}:{b}" for s in res["floodnet_storms"] for b in H._active_boxes(s)]
print(sum(1 for k in keys if not lg.get(k, {}).get("done") and lg.get(k, {}).get("tries", 0) < 3))
PYEOF
}
log "chain 2 start (one worker, retries, watchdog)"; clean
while [ ! -f "$DONE" ]; do
  N=$(pending 2>/dev/null); log "pending items: $N"
  case "$N" in ''|*[!0-9]*) log "pending check failed"; sleep 600; continue;; esac
  if [ "$N" -gt 0 ]; then
    worker "units" "$L/heldout_units.log"
    for k in 0 1 2; do worker "fn $k 3" "$L/heldout_fn$k.log"; done; sleep 30; continue
  fi
  wait_ready
  if [ ! -f "$F/results/test_r3.json" ]; then log "score (once)"
    "$PY" -m experiments.flood_round3.heldout_r3 score >> "$L/heldout_score.log" 2>&1 || { log "score FAILED: stopped for a human"; exit 1; }; fi
  "$PY" "$F/run/status_test_r3.py" >> "$LOG" 2>&1; git add "$F/STATUS.md" "$F/results/test_r3.json"
  python3 tools/secrets_scan.py --staged >> "$LOG" 2>&1 && git commit -q -m "Round 3 one-shot held-out test result

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && sh tools/safe_push.sh origin exp/flood-round3 >> "$LOG" 2>&1 && { touch "$DONE"; log "R3 TEST ALL DONE"; } || { log "push FAILED: stopped for a human"; exit 1; }
done
