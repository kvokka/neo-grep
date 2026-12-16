X=$1; E=$X/047-final-measurement; R=$E/results; C=$X/_cache/047r
unset NG_INDEX_DIR NG_AUTO_INDEX
cd $X/..
sha256sum target/release/ng $C/ng
mise x -- cargo test --release --test oracle --test exact_review --test ast -- --nocapture 2>&1 | grep -E '^test |test result|argument lists|skipped|comparisons|panicked|Running'
sha256sum target/release/ng
fuzz() { seed=$1; shift; echo "seed $seed modes ${*:-default}: $(python3 $X/015-exact-path-fixes/fuzz.py $C/ng $seed 150 "$@" 2>&1 | tail -6)"; }
export C X
i=0
for modes in "" "" "" "hidden" "hidden" "absolute" "absolute" "hidden absolute" "ignored" "ignored" "hidden ignored" "absolute ignored" "ends" "ends" "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  fuzz $((9000000 + i * 10000)) $modes &
  i=$((i + 1)); [ $((i % 6)) = 0 ] && wait
done
wait
