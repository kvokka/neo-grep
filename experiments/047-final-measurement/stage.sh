#!/bin/sh
# stage.sh NAME CMD...: waits until the machine is quiet, takes the lock, sets the environment, runs CMD and logs the load and
# every foreign process that takes more than a fifth of a core.
X=$(cd "$(dirname "$0")/.." && pwd)
C=${STAGE_CACHE:-$X/_cache/047r}
M=$HOME/.local/share/mise/installs
PATH=$(ls -d "$M"/ripgrep/16.0/ripgrep-*):$M/ast-grep/0.51:$M/hyperfine/latest/.mise-bins:$M/python/3.15/bin:$PATH
export PATH NG="$C/ng" SPAWN="$C/bin/spawn" NG_INDEX_DIR="$C/idx" NG_AUTO_INDEX=0
name=$1; shift
busy() { LC_ALL=C top -bn2 -d "${1:-3}" | awk '/^%Cpu/ {idle = $8} END {print int(100 - idle)}'; }
log=$C/stages.log
for _ in $(seq 60); do b=$(busy); [ "$b" -lt 10 ] && break; sleep 20; done
echo "$(date '+%F %T') $name start busy=$b% $(cut -d' ' -f1-3 /proc/loadavg)" >> "$log"
(while sleep 20; do LC_ALL=C top -bn2 -d 1 -w 200 | awk -v n="$name" -v t="$(date +%T)" '/^top/ {k++} k == 2 && $1 ~ /^[0-9]+$/ && $9 > 20 && $12 !~ /^(rg|ng|ast-grep|sg|hyperfine|python.*|semble|zg|spawn|time|uv|node|top|MainThread)$/ {print t, n, $12, $9}'; done >> "$C/foreign.log") &
watch=$!
start=$(date +%s)
flock "$X/_cache/heavy.lock" "$@"
code=$?
kill $watch
echo "$(date '+%F %T') $name end code=$code $(cut -d' ' -f1-3 /proc/loadavg) $(($(date +%s) - start)) s" >> "$log"
exit $code
