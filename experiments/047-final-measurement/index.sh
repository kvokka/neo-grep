#!/bin/sh
set -eu
X=$(cd "$(dirname "$0")/.." && pwd)
cache=$(cd "${STAGE_CACHE:-$X/_cache/047r}" && pwd -P)
corpus=$(cd "$HOME/proj/work/t3code" && pwd -P)
case "$cache/" in "$corpus/"*) echo "Keep the index cache outside $corpus" >&2; exit 1 ;; esac
# NG_INDEX_DIR can even be relative to the corpus. Never use it as scratch.
work=$(mktemp -d "$cache/text.XXXXXXXX") || { echo "Cannot prepare text indexes in $cache" >&2; exit 1; }
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
export NG_AUTO_INDEX=0
build() {
  sample=$("$SPAWN" "$NG" index --only text "$@") || { echo "spawn failed in $PWD" >&2; exit 1; }
  echo "$sample"
  echo "$sample" | awk 'NF != 4 || $4 != "0" {exit 1}' || { echo "index failed in $PWD: $sample" >&2; exit 1; }
}
cd "$corpus"
for mode in default all; do
  if [ "$mode" = all ]; then echo all parts; fi
  for round in 1 2 3 4 5 6 7; do
    export NG_INDEX_DIR="$work/$mode-$round"
    mkdir "$NG_INDEX_DIR"
    if [ "$mode" = all ]; then build --hidden --no-ignore; else build; fi
    if [ "${mode}-$round" != all-7 ]; then rm -rf -- "$NG_INDEX_DIR"; fi
  done
done
ls -l "$NG_INDEX_DIR"
for d in juju OpenTripPlanner iggy galaxy gravitino velox OrchardCore flow; do
  cd "$X/_data/heldout/$d"
  changes=$(git status --short)
  printf '%s\n' "$changes" | head -3
  git rev-parse --short HEAD
  build
done
# Publish only the complete generation. In-flight readers keep their directory.
echo "$NG_INDEX_DIR" > "$work/current"
trap '' HUP INT TERM
mv -T "$work/current" "$cache/text.current"
trap - EXIT
