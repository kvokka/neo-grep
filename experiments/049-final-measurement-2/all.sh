#!/bin/sh
# all.sh: every stage in order. The binary is _cache/049/ng, spawn.c of 047 is _cache/049/bin/spawn.
set -e
X=$(cd "$(dirname "$0")/.." && pwd); D=$X/049-final-measurement-2
export X STAGE_CACHE="$X/_cache/049"
case ${1:-} in
index) "$X/047-final-measurement/stage.sh" index sh "$X/047-final-measurement/index.sh" > "$D/results/index-text.txt" 2>&1 ||
  { echo "Index stage failed, see $D/results/index-text.txt" >&2; exit 1; } ;;
exact | semantic | accuracy | equality) mise x -- bash "$D/$1.sh" "$X" ;;
*) echo "Usage: all.sh index|exact|semantic|accuracy|equality" >&2; exit 2 ;;
esac
