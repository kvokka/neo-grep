#!/bin/sh
# All tools on the four held-out sets. From experiments/bench: NG_BIN=<ng built from main> sh ../034-blind-judging/run.sh
set -e
out=../034-blind-judging/results
export NG_INDEX_DIR="$PWD/../_cache/034/ng-index" SEMBLE_CACHE_LOCATION="$PWD/../_cache/034/semble"
for set in juju otp iggy galaxy; do
  for tool in neo-grep zvec-grep zvec-grep-short; do
    mise x -- uv run t3.py run $tool --scope $set --out $out/$tool-$set.json
  done
  for tool in semble semble-all; do
    flock ../_cache/heavy.lock mise x -- uv run t3.py run $tool --scope $set --out $out/$tool-$set.json
  done
done
