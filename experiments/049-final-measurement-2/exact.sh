#!/bin/sh
set -eu
X=$(cd "$1" && pwd); E=$X/049-final-measurement-2; R=$E/results; NG=$X/_cache/049/ng
exec 3>&2
stage() {
  sh "$X/047-final-measurement/stage.sh" "$@" || { echo "Exact stage $1 failed" >&3; exit 1; }
}
export STAGE_CACHE="$X/_cache/049"
export RG="rg -n" NG_RG="$NG grep" NG_SG="$NG ast" RUNS=15
stage 1-suite-huge bash "$X/003-exact-structural-baselines/run.sh" ../../049-final-measurement-2/results/suite-huge > "$R/suite-huge.txt" 2> "$X/_cache/049/suite1.err"
stage 1-suite-plain python3 "$X/038-exact-memory/nothp.py" bash "$X/003-exact-structural-baselines/run.sh" ../../049-final-measurement-2/results/suite-plain > "$R/suite-plain.txt" 2> "$X/_cache/049/suite2.err"
unset RG NG_RG NG_SG RUNS
stage 1-measure python3 "$X/047-final-measurement/measure.py" "$R/suite.json" 15 suite > "$R/suite.txt" 2>&1
stage 2-run.py python3 "$X/023-heldout-exact/run.py" "$NG" juju otp iggy galaxy gravitino velox orchard flow > "$R/run-023.tsv" 2>&1
work=$(mktemp -d "$R/trees.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
stage 2-measure python3 "$X/047-final-measurement/measure.py" "$work/trees.json" 10 juju,otp,iggy,galaxy,gravitino,velox,orchard,flow > "$R/trees.txt" 2>&1
python3 -c '
import json, sys
d = json.load(open(sys.argv[2]))
for g in {r["group"] for r in d["rows"]}:
    json.dump(d | {"rows": [r for r in d["rows"] if r["group"] == g]}, open(f"{sys.argv[1]}/trees-{g}.json", "w"))' "$R" "$work/trees.json"
stage 3-cpp python3 "$X/047-final-measurement/measure.py" "$R/cpp.json" 10 cpp > "$R/cpp.txt" 2>&1
stage 4-moved python3 "$X/047-final-measurement/measure.py" "$R/moved.json" 30 moved,walk > "$R/moved.txt" 2>&1
stage bytes python3 "$E/stable.py" 5 suite,juju,otp,iggy,galaxy,gravitino,velox,orchard,flow,cpp > "$R/bytes.txt" 2>&1
stage named python3 "$E/named.py" "$R/named.json" 60 > "$R/named.txt" 2>&1
