#!/bin/sh
# v2 label QA part B (EE; one heavy worker; pauses for round 3 inside). Resumable.
#   check: grep -v "EE ok" ~/.cache/geowatch/m678v2/qa_b.log | tail
LOG="$HOME/.cache/geowatch/m678v2/qa_b.log"
PY="$HOME/geowatch/geowatch-env/bin/python"
cd "$HOME/gw-r3pin-r35" || exit 1
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 PYTHONPATH=".:$HOME/gw-m678v2/experiments/flood_m678:$HOME/.cache/geowatch/flood_learned/pylib"
while [ "$(memory_pressure | tail -1 | grep -o '[0-9]*')" -lt 20 ]; do echo "$(date -u) memory < 20 %: paused" >> "$LOG"; sleep 300; done
echo "== $(date -u) drive_test" >> "$LOG"
"$PY" -B "$HOME/gw-m678v2/experiments/flood_m678/v2/drive_test.py" >> "$LOG" 2>&1
echo "== $(date -u) label_qa_b" >> "$LOG"
"$PY" -B "$HOME/gw-m678v2/experiments/flood_m678/v2/label_qa_b.py" >> "$LOG" 2>&1
echo "== $(date -u) done" >> "$LOG"
