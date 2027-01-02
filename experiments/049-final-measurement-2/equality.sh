#!/bin/sh
set -eu
# equality.sh X: all tests with ast-grep on PATH, the fuzzers of `ng grep` and `ng ast` with new seeds, the scripts of both reviews
# (they run target/release/ng). Through `mise x`: ripgrep 16 and ast-grep 0.51 on PATH.
X=$(cd "$1" && pwd); N=$X/_cache/049/ng; R=$X/049-final-measurement-2/results
unset NG_INDEX_DIR NG_AUTO_INDEX NG_REFERENCE_DIR
cd "$X/.." || exit
rg --version
ast-grep --version
cargo test --release -- --nocapture || { echo "cargo test --release -- --nocapture failed" >&2; exit 1; }
NG_FUZZ_ROUNDS=2000000 cargo test --release damaged -- --nocapture || { echo "NG_FUZZ_ROUNDS=2000000 cargo test --release damaged -- --nocapture failed" >&2; exit 1; }
sha256sum target/release/ng "$N"
python3 "$X/047-final-measurement/repro033.py" > "$R/repro-033.txt" 2>&1 || { echo "repro033.py failed, see $R/repro-033.txt" >&2; exit 1; }
python3 "$X/046-astra-review-2/repro.py" > "$R/repro-046.txt" 2>&1 || { echo "repro.py failed, see $R/repro-046.txt" >&2; exit 1; }
exec bash "$X/047-final-measurement/batches.sh" "$N" regular 11000000 11000
