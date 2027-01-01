#!/bin/sh
# equality.sh NG: the fuzzer of 015 in the modes of 047, with other seeds, and fuzz_big.py. ripgrep 16 must be on PATH.
X=$(cd "$(dirname "$0")/.." && pwd)
i=0
fuzz() { seed=$((10000000 + i * 10000)); echo "seed $seed modes ${*:-default}: $(python3 "$X/015-exact-path-fixes/fuzz.py" "$NG" "$seed" 150 "$@" 2>&1 | tail -6)"; }
big() { echo "big, seed $1: $(python3 "$X/048-named-paths/fuzz_big.py" "$NG" "$1" 60 2>&1 | tail -6)"; }
NG=$1
for modes in "" "" "" hidden hidden absolute absolute "hidden absolute" ignored ignored "hidden ignored" "absolute ignored" ends ends "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  IFS=' ' read -r first second third <<EOF
$modes
EOF
  fuzz ${first:+"$first"} ${second:+"$second"} ${third:+"$third"} &
  i=$((i + 1)); [ $((i % 6)) = 0 ] && wait
done
for seed in 1000 2000 3000 4000 5000 6000 7000 8000 9000; do big "$seed" & done
wait
