#!/bin/sh
# Runs variants one by one and frees the heavy lock between them, so that other agents get their turn.
# Usage: ./run.sh t3|dev VARIANT...
cd "$(dirname "$0")/../bench" || exit 1
set_=$1; shift
for v in "$@"; do
  flock ../_cache/heavy.lock mise x -- uv run ../012-chunking/lab.py "$set_" "$v" 2>&1 | grep -v "^Language\|^Skipped"
done
