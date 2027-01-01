#!/bin/sh
X=$1; E=$X/047-final-measurement; S=$E/stage.sh; R=$E/results; NG=$X/_cache/047r/ng
export RG="rg -n" NG_RG="$NG grep" NG_SG="$NG ast" RUNS=15
"$S" 1-suite-huge bash "$X/003-exact-structural-baselines/run.sh" ../../047-final-measurement/results/suite-huge > "$R/suite-huge.txt" 2> "$X/_cache/047r/suite1.err"
"$S" 1-suite-plain python3 "$X/038-exact-memory/nothp.py" bash "$X/003-exact-structural-baselines/run.sh" ../../047-final-measurement/results/suite-plain > "$R/suite-plain.txt" 2> "$X/_cache/047r/suite2.err"
unset RG NG_RG NG_SG RUNS
"$S" 1-measure python3 "$E/measure.py" "$R/suite.json" 15 suite > "$R/suite.txt" 2>&1
"$S" 2-run.py python3 "$X/023-heldout-exact/run.py" "$NG" juju otp iggy galaxy gravitino velox orchard flow > "$R/run-023.tsv" 2>&1
"$S" 2-measure python3 "$E/measure.py" "$R/trees.json" 10 juju,otp,iggy,galaxy,gravitino,velox,orchard,flow > "$R/trees.txt" 2>&1
python3 -c '
import json, sys
d = json.load(open(sys.argv[1] + "/trees.json"))
for g in {r["group"] for r in d["rows"]}:
    json.dump(d | {"rows": [r for r in d["rows"] if r["group"] == g]}, open(f"{sys.argv[1]}/trees-{g}.json", "w"))' "$R" && rm "$R/trees.json"
"$S" 3-cpp python3 "$E/measure.py" "$R/cpp.json" 10 cpp > "$R/cpp.txt" 2>&1
"$S" 4-moved python3 "$E/measure.py" "$R/moved.json" 30 moved,walk > "$R/moved.txt" 2>&1
