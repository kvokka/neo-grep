#!/bin/sh
X=$1; E=$X/049-final-measurement-2; cd "$X/bench" || exit
for repo in t3code juju galaxy; do
  for stage in build query latency pause editmcp memory edit; do
    env STAGE_CACHE="$X/_cache/049" "$X/047-final-measurement/stage.sh" "56-$stage-$repo" mise x -- uv run "$E/semantic.py" "$stage" "$repo" > "$X/_cache/049/sem-$stage-$repo.log" 2>&1
  done
done
