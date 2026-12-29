#!/bin/sh
# The five runs on both sets. From experiments/bench: NG_BIN=<ng built from main> sh ../042-heldout-sets-3/run.sh
set -e
out=../042-heldout-sets-3/results
mkdir -p $out
export NG_INDEX_DIR="$PWD/../_cache/042/ng-index" SEMBLE_CACHE_LOCATION="$PWD/../_cache/042/semble"
for set in orchard flow; do
  for tool in ${TOOLS:-neo-grep semble semble-all zvec-grep zvec-grep-short}; do
    case $tool in semble*) lock="flock ../_cache/heavy.lock" ;; *) lock= ;; esac
    $lock mise x -- uv run t3.py run "$tool" --scope $set --out "$out/$tool-$set.json"
  done
done
