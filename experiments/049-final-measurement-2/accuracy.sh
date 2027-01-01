#!/bin/sh
# stages 7 and 8; no timing
X=$1; E=$X/049-final-measurement-2; R=$E/results; C=$X/_cache/049
cd "$X/bench" || exit; export NG_BIN="$C/ng" HF_HUB_OFFLINE=1
for mode in memory index; do
  export NG_INDEX_DIR="$C/idx-acc-$mode" NG_AUTO_INDEX=0; rm -rf "$NG_INDEX_DIR"; mkdir -p "$NG_INDEX_DIR"
  if [ "$mode" = index ]; then
    uv run python -c "import bench; s = bench.load_specs(); print(*(bench.repo_dir(s[r]) for r in s), sep='\n')" | while IFS= read -r d; do "$NG_BIN" index "$d" </dev/null 2>/dev/null || echo "no index: $d"; done
    "$NG_BIN" index "$X/_data/t3code-fair" 2>/dev/null
    echo "index files: $(find "$NG_INDEX_DIR" -mindepth 1 -maxdepth 1 ! -name ".*" | wc -l)"
  fi
  uv run bench.py run neo-grep --out "$R/accuracy-semble-$mode.json" 2> "$C/bench-$mode.err"
  uv run t3.py run neo-grep --out "$R/accuracy-t3code-$mode.json" > "$C/t3-$mode.out" 2>&1
  echo "== $mode"
  python3 "$X/047-final-measurement/accuracy.py" "$X/043-tune-gravitino-velox/results/043-semble-bench.json" "$R/accuracy-semble-$mode.json" splits.json
  python3 "$X/047-final-measurement/accuracy.py" "$X/043-tune-gravitino-velox/results/043-fair.json" "$R/accuracy-t3code-$mode.json" t3-splits.json
done
