#!/bin/sh
# equality.sh X: all tests with ast-grep on PATH, the fuzzers of `ng grep` and `ng ast` with new seeds, the scripts of both reviews
# (they run target/release/ng). Through `mise x`: ripgrep 16 and ast-grep 0.51 on PATH.
X=$1; N=$X/_cache/049/ng; R=$X/049-final-measurement-2/results
unset NG_INDEX_DIR NG_AUTO_INDEX
cd "$X/.." || exit
echo "rg $(rg --version | head -1), $(ast-grep --version)"
cargo test --release -- --nocapture 2>&1 | grep -E '^test |test result|argument lists|skipped|comparisons|panicked|Running'
NG_FUZZ_ROUNDS=2000000 cargo test --release damaged -- --nocapture 2>&1 | grep -E 'damaged|test result: .* [1-9][0-9]* passed'
sha256sum target/release/ng "$N"
python3 "$X/047-final-measurement/repro033.py" > "$R/repro-033.txt" 2>&1
python3 "$X/046-astra-review-2/repro.py" > "$R/repro-046.txt" 2>&1
fuzz() { seed=$1; shift; echo "seed $seed modes ${*:-default}: $(python3 "$X/015-exact-path-fixes/fuzz.py" "$N" "$seed" 150 "$@" 2>&1 | tail -n 6)"; }
i=0
for modes in "" "" "" hidden hidden absolute absolute "hidden absolute" ignored ignored "hidden ignored" "absolute ignored" ends ends "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  IFS=' ' read -r first second third <<EOF
$modes
EOF
  fuzz $((11000000 + i * 10000)) ${first:+"$first"} ${second:+"$second"} ${third:+"$third"} &
  i=$((i + 1)); [ $((i % 6)) = 0 ] && wait
done
for seed in 11000 12000 13000 14000 15000 16000 17000 18000 19000; do echo "big, seed $seed: $(python3 "$X/048-named-paths/fuzz_big.py" "$N" "$seed" 60 2>&1 | tail -n 6)" & done
wait
