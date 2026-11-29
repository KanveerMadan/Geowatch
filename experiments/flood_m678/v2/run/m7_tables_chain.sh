#!/bin/sh
# v2: wait for QA part B, then M7 DEV tables (one heavy EE worker). Resumable.
LOG="$HOME/.cache/geowatch/m678v2/m7_tables.log"
PY="$HOME/geowatch/geowatch-env/bin/python"
until [ "$(grep -c "== .* done" "$HOME/.cache/geowatch/m678v2/qa_b.log")" -ge 2 ] && ! pgrep -f "qa_b_chain.sh|label_qa_b.py" >/dev/null; do sleep 60; done
cd "$HOME/gw-r3pin-r35" || exit 1
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 PYTHONPATH=".:$HOME/gw-m678v2/experiments/flood_m678:$HOME/.cache/geowatch/flood_learned/pylib"
while [ "$(memory_pressure | tail -1 | grep -o '[0-9]*')" -lt 20 ]; do echo "$(date -u) memory < 20 %: paused" >> "$LOG"; sleep 300; done
echo "== $(date -u) m7_tables" >> "$LOG"
"$PY" -B "$HOME/gw-m678v2/experiments/flood_m678/v2/m7_tables.py" >> "$LOG" 2>&1
echo "== $(date -u) done" >> "$LOG"
