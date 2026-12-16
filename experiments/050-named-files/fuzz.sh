#!/bin/sh
# fuzz.sh NG SEED RUNS ROUNDS: fuzz_named.py in RUNS processes, eight at a time, with seeds 100000 apart.
D=$(cd "$(dirname "$0")" && pwd)
i=0
while [ $i -lt "$3" ]; do
  python3 "$D/fuzz_named.py" "$1" $(($2 + i * 100000)) "$4" 2>&1 | tail -n 8 &
  i=$((i + 1)); [ $((i % 8)) = 0 ] && wait
done
wait
