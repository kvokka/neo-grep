#!/bin/sh
X=$1; C=$X/_cache/047r
unset NG_INDEX_DIR NG_AUTO_INDEX
cd "$X/.." || exit
sha256sum target/release/ng "$C/ng"
mise x -- cargo test --release --test oracle --test exact_review --test ast -- --nocapture 2>&1 | grep -E '^test |test result|argument lists|skipped|comparisons|panicked|Running'
sha256sum target/release/ng
fuzz() { seed=$1; shift; echo "seed $seed modes ${*:-default}: $(python3 "$X/015-exact-path-fixes/fuzz.py" "$C/ng" "$seed" 150 "$@" 2>&1 | tail -6)"; }
export C X
i=0
for modes in "" "" "" "hidden" "hidden" "absolute" "absolute" "hidden absolute" "ignored" "ignored" "hidden ignored" "absolute ignored" "ends" "ends" "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  IFS=' ' read -r first second third <<EOF
$modes
EOF
  fuzz $((9000000 + i * 10000)) ${first:+"$first"} ${second:+"$second"} ${third:+"$third"} &
  i=$((i + 1)); [ $((i % 6)) = 0 ] && wait
done
wait
