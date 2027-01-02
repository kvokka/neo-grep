#!/bin/sh
set -eu
# exact.sh: stages 1, 2 and 4 of 047 with the binary _cache/048/ng, then the rg checks with the same code linked to the shared
# glibc, _cache/048dyn/ng. Each of the two directories also has the index (idx) and the parent process (bin/spawn) of 047.
X=$(cd "$(dirname "$0")/.." && pwd)
exec 3>&2
stage() {
  sh "$X/047-final-measurement/stage.sh" "$@" || { echo "Exact stage $1 failed" >&3; exit 1; }
}
E=$X/047-final-measurement; R=$X/048-named-paths/results
export STAGE_CACHE="$X/_cache/048"
NG=$STAGE_CACHE/ng
trees=juju,otp,iggy,galaxy,gravitino,velox,orchard,flow
stage 1-measure python3 "$E/measure.py" "$R/suite.json" 15 suite > "$R/suite.txt" 2>&1
stage 2-measure python3 "$E/measure.py" "$R/trees.json" 10 $trees > "$R/trees.txt" 2>&1
stage 4-moved python3 "$E/measure.py" "$R/moved.json" 30 moved,walk > "$R/moved.txt" 2>&1
export RG="rg -n" NG_RG="$NG grep" NG_SG="$NG ast" RUNS=15
stage 1-suite-huge bash "$X/003-exact-structural-baselines/run.sh" ../../048-named-paths/results/suite-huge > "$R/suite-huge.txt" 2>&1
stage 1-suite-plain python3 "$X/038-exact-memory/nothp.py" bash "$X/003-exact-structural-baselines/run.sh" ../../048-named-paths/results/suite-plain > "$R/suite-plain.txt" 2>&1
unset RG NG_RG NG_SG RUNS
export STAGE_CACHE="$X/_cache/048dyn"
stage dynamic python3 "$E/measure.py" "$STAGE_CACHE/all.json" 10 $trees,moved,walk '(-ex-|^-|^[^-]*$)' > "$R/dynamic.txt" 2>&1
