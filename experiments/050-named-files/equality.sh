#!/bin/sh
# equality.sh NG: fuzz_named.py, and the fuzzers of 015 and 048 as in 048/equality.sh with other seeds. ripgrep 16 must be on PATH.
X=$(cd "$(dirname "$0")/.." && pwd)
NG=$1
sh "$X/050-named-files/fuzz.sh" "$NG" 40000000 48 110
i=0
fuzz() { seed=$((13000000 + i * 10000)); echo "seed $seed modes ${*:-default}: $(python3 "$X/015-exact-path-fixes/fuzz.py" "$NG" "$seed" 150 "$@" 2>&1 | tail -6)"; }
for modes in "" "" "" hidden hidden absolute absolute "hidden absolute" ignored ignored "hidden ignored" "absolute ignored" ends ends "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  IFS=' ' read -r first second third <<EOF
$modes
EOF
  fuzz ${first:+"$first"} ${second:+"$second"} ${third:+"$third"} &
  i=$((i + 1)); [ $((i % 6)) = 0 ] && wait
done
for seed in 31000 32000 33000 34000 35000 36000 37000 38000 39000; do echo "big, seed $seed: $(python3 "$X/048-named-paths/fuzz_big.py" "$NG" "$seed" 60 2>&1 | tail -6)" & done
wait
