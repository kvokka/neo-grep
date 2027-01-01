#!/bin/sh
set -eu
trap 'exit 1' HUP INT TERM
# stages 7 and 8; no timing
X=$(cd "$1" && pwd)
case ${2:-047} in
  047) R=$X/047-final-measurement/results; C=$X/_cache/047r ;;
  049) R=$X/049-final-measurement-2/results; C=$X/_cache/049 ;;
  *) echo "Expected experiment 047 or 049" >&2; exit 2 ;;
esac
cd "$X/bench" || exit; export NG_BIN="$C/ng" HF_HUB_OFFLINE=1
work=$(mktemp -d "$C/accuracy.XXXXXXXX") || { echo "Cannot prepare accuracy indexes in $C" >&2; exit 1; }
cleanup() {
  if [ "$?" != 0 ]; then echo "Accuracy failed in ${mode:-setup} mode. See logs in $C." >&2; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
for mode in memory index; do
  export NG_INDEX_DIR="$work/$mode" NG_AUTO_INDEX=0; mkdir "$NG_INDEX_DIR"
  if [ "$mode" = index ]; then
    uv run python -c "import bench; s = bench.load_specs(); print(*(bench.repo_dir(s[r]) for r in s), sep='\n')" > "$work/repos"
    test -s "$work/repos" || { echo "Missing benchmark repositories" >&2; exit 1; }
    while IFS= read -r d; do
      test -d "$d" || { echo "Missing repository: $d" >&2; exit 1; }
      "$NG_BIN" index "$d" </dev/null
    done < "$work/repos"
    "$NG_BIN" index "$X/_data/t3code-fair"
    find "$NG_INDEX_DIR" -mindepth 1 -maxdepth 1 ! -name ".*" > "$work/indexes"
    count=$(wc -l < "$work/indexes")
    echo "index files: $count"
  fi
  uv run bench.py run neo-grep --out "$R/accuracy-semble-$mode.json" 2> "$C/bench-$mode.err"
  uv run t3.py run neo-grep --out "$R/accuracy-t3code-$mode.json" > "$C/t3-$mode.out" 2>&1
  echo "== $mode"
  python3 "$X/047-final-measurement/accuracy.py" "$X/043-tune-gravitino-velox/results/043-semble-bench.json" "$R/accuracy-semble-$mode.json" splits.json
  python3 "$X/047-final-measurement/accuracy.py" "$X/043-tune-gravitino-velox/results/043-fair.json" "$R/accuracy-t3code-$mode.json" t3-splits.json
done
