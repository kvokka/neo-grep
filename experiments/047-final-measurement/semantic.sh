#!/bin/sh
X=$1; E=$X/047-final-measurement; cd "$X/bench" || exit
for repo in t3code juju galaxy; do
  for stage in build query latency pause editmcp memory edit; do
    "$E/stage.sh" "56-$stage-$repo" mise x -- uv run "$E/semantic.py" "$stage" "$repo" > "$X/_cache/047r/sem-$stage-$repo.log" 2>&1
  done
done
