#!/bin/sh
set -eu
# exact.sh: the named files of 049 and those of flags.py, with the binary before (_cache/050/before/ng) and after (_cache/050/ng),
# then the rg rows of the stages 1, 2 and 4 of 049. Each of the two directories also has the index (idx) and bin/spawn of 047.
X=$(cd "$(dirname "$0")/.." && pwd)
exec 3>&2
stage() {
  sh "$X/047-final-measurement/stage.sh" "$@" || { echo "Exact stage $1 failed" >&3; exit 1; }
}
E=$X/047-final-measurement; R=$X/050-named-files/results
for at in 050/before 050; do
  export STAGE_CACHE="$X/_cache/$at"
  to=$(basename $at | sed 's/050/after/')
  stage "named-$to" python3 "$X/049-final-measurement-2/named.py" "$R/named-$to.json" 60 050 > "$R/named-$to.txt" 2>&1
  stage "flags-$to" python3 "$X/050-named-files/flags.py" "$R/flags-$to.json" 60 > "$R/flags-$to.txt" 2>&1
done
stage 1-suite python3 "$E/measure.py" "$R/suite.json" 15 suite '^rg' > "$R/suite.txt" 2>&1
stage 2-trees python3 "$E/measure.py" "$R/trees.json" 10 juju,otp,iggy,galaxy,gravitino,velox,orchard,flow -ex- > "$R/trees.txt" 2>&1
stage 4-moved python3 "$E/measure.py" "$R/moved.json" 30 moved,walk > "$R/moved.txt" 2>&1
