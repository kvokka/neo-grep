#!/bin/sh
set -eu
X=$(cd "$1" && pwd); C=$X/_cache/047r
unset NG_INDEX_DIR NG_AUTO_INDEX
cd "$X/.." || exit
sha256sum target/release/ng "$C/ng"
mise x -- cargo test --release --test oracle --test exact_review --test ast -- --nocapture || { echo "mise x -- cargo test --release --test oracle --test exact_review --test ast -- --nocapture failed" >&2; exit 1; }
sha256sum target/release/ng
exec bash "$X/047-final-measurement/batches.sh" "$C/ng" regular 9000000
