#!/bin/sh
set -eu
X=$(cd "$1" && pwd)
case ${2:-047} in
  047) E=$X/047-final-measurement; C=$X/_cache/047r ;;
  049) E=$X/049-final-measurement-2; C=$X/_cache/049 ;;
  *) echo "Expected experiment 047 or 049" >&2; exit 2 ;;
esac
cd "$X/bench"
work=$(mktemp -d "$C/semantic.XXXXXXXX") || { echo "Cannot prepare semantic trees in $C" >&2; exit 1; }
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
export SEMANTIC_WORK="$work" STAGE_CACHE="$C"
for repo in t3code juju galaxy; do
  for stage in build query latency pause editmcp memory edit; do
    log=$C/sem-$stage-$repo.log
    "$X/047-final-measurement/stage.sh" "56-$stage-$repo" mise x -- uv run "$E/semantic.py" "$stage" "$repo" > "$log" 2>&1 ||
      { echo "Semantic $stage failed for $repo, see $log" >&2; exit 1; }
  done
done
echo "$work" > "$work/current"
trap '' HUP INT TERM
mv -T "$work/current" "$C/semantic.current"
trap - EXIT
