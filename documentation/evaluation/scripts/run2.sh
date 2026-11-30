#!/bin/sh
# Reproduce every no-feedback run: one fresh process per (search, setting).
# The order of the processes is rotated over the searches (protocol.json
# "processes"), so that no setting always pays the endpoint's cold cost.
# Usage: sh run2.sh [search ...]   (default: all three)
REPO=/Users/gabriel.hoogerwerfvu.nl/Pictures/MuseumHackaton
EV=$(cd "$(dirname "$0")" && pwd)
cd "$REPO" || exit 1
export PYTHONDONTWRITEBYTECODE=1
order_for() {
  case "$1" in
    amuletten)   echo "b1 b2 t w0 w0.25 w0.5 w1" ;;
    grafbeelden) echo "w1 w0.5 w0.25 w0 t b2 b1" ;;
    initiatie)   echo "w0 w0.25 w0.5 w1 b1 b2 t" ;;
  esac
}
for search in ${@:-amuletten grafbeelden initiatie}; do
  for proc in $(order_for "$search"); do
    "$REPO/.venv/bin/python" "$EV/run_eval2.py" "$search" "$proc" 2>&1 \
      | grep -v "Redirects are currently\|Loading weights\|^Batches" \
      | tee -a "$EV/run_output.txt"
  done
done
