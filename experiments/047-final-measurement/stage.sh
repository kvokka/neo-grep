#!/bin/sh
# stage.sh NAME CMD...: waits until the machine is quiet, takes the lock, sets the environment, runs CMD and logs the load and
# every foreign process that takes more than a fifth of a core.
set -eu
X=$(cd "$(dirname "$0")/.." && pwd)
C=$(cd "${STAGE_CACHE:-$X/_cache/047r}" && pwd -P)
export X STAGE_CACHE="$C"
export NG="$C/ng" SPAWN="$C/bin/spawn" NG_INDEX_DIR="$C/idx" NG_AUTO_INDEX=0
if [ "$1" != index ] && [ -f "$C/text.current" ]; then
  NG_INDEX_DIR=$(cat "$C/text.current")
  test -d "$NG_INDEX_DIR" || { echo "Missing text index $NG_INDEX_DIR" >&2; exit 1; }
fi
if [ -d "$HOME/proj/work/t3code" ]; then
  corpus=$(cd "$HOME/proj/work/t3code" && pwd -P)
  case "$C/" in "$corpus/"*) echo "Keep the stage cache outside $corpus" >&2; exit 1 ;; esac
fi
name=$1; shift
busy() { stats=$(LC_ALL=C top -bn2 -d "${1:-3}") || return 1; echo "$stats" | awk '/^%Cpu/ {idle = $8} END {print int(100 - idle)}'; }
log=$C/stages.log
for _ in $(seq 60); do b=$(busy); [ "$b" -lt 10 ] && break; sleep 20; done
echo "$(date '+%F %T') $name start busy=$b% $(cut -d' ' -f1-3 /proc/loadavg)" >> "$log"
(
  trap 'kill "$timer" 2>/dev/null || :; wait "$timer" || :; exit' TERM
  while :; do
    sleep 20 &
    timer=$!
    wait "$timer"
    LC_ALL=C top -bn2 -d 1 -w 200 | awk -v n="$name" -v t="$(date +%T)" '/^top/ {k++} k == 2 && $1 ~ /^[0-9]+$/ && $9 > 20 && $12 !~ /^(rg|ng|ast-grep|sg|hyperfine|python.*|semble|zg|spawn|time|uv|node|top|MainThread)$/ {print t, n, $12, $9}'
  done
) >> "$C/foreign.log" 2>&1 &
watch=$!
trap 'kill "$watch" 2>/dev/null || :; wait "$watch" || :; exit 1' HUP INT TERM
start=$(date +%s)
code=0
flock "$X/_cache/heavy.lock" "$@" || code=$?
kill "$watch" 2>/dev/null || :
wait "$watch" || :
trap - HUP INT TERM
if [ "$code" != 0 ]; then echo "Stage $name failed ($code)" >&2; fi
echo "$(date '+%F %T') $name end code=$code $(cut -d' ' -f1-3 /proc/loadavg) $(($(date +%s) - start)) s" >> "$log"
exit $code
