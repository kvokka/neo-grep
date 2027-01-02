#!/usr/bin/env bash
# batches.sh NG regular FIRST [FIRST_BIG] | NG named FIRST RUNS ROUNDS
set -eu
X=$(cd "$(dirname "$0")/.." && pwd)
NG=$1
work=$(mktemp -d) || { echo "Cannot prepare fuzz logs" >&2; exit 1; }
trap 'rm -rf -- "$work"' EXIT
pids=() labels=()
stop() {
  trap '' INT TERM HUP
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || :; done
  wait
  exit 1
}
trap stop INT TERM HUP
launch() {
  local kind=$1 file=$2 seed=$3 rounds=$4
  shift 4
  labels+=("$kind seed $seed modes ${*:-default}")
  python3 "$X/$file" "$NG" "$seed" "$rounds" "$@" > "$work/${#pids[@]}" 2>&1 &
  pids+=("$!")
}
finish() {
  local i code failed=0
  for i in "${!pids[@]}"; do
    code=0
    wait "${pids[i]}" || code=$?
    unset 'pids[i]'
    if ((code)); then
      echo "${labels[i]} failed ($code)" >&2
      cat "$work/$i" >&2 || :
      failed=1
    elif ! summary=$(tail -n 1 "$work/$i") || [[ ! $summary =~ ^ok[[:space:]][1-9][0-9]*[[:space:]] ]]; then
      echo "${labels[i]}: no completed comparisons" >&2
      failed=1
    else
      echo "${labels[i]}"
      tail -n "$1" "$work/$i" || failed=1
    fi
  done
  labels=() pids=()
  return "$failed"
}
if [[ $2 == named ]]; then
  if [[ ! $4 =~ ^[1-9][0-9]*$ || ! $5 =~ ^[1-9][0-9]*$ ]]; then
    echo "Expected positive named runs and rounds" >&2
    exit 2
  fi
  for ((i=0; i<$4; i++)); do
    launch named 050-named-files/fuzz_named.py "$(($3 + i * 100000))" "$5"
    if ((i % 8 == 7)); then finish 8; fi
  done
  finish 8
  exit
fi
i=0
for modes in "" "" "" hidden hidden absolute absolute "hidden absolute" ignored ignored "hidden ignored" "absolute ignored" ends ends "ends hidden" "ends absolute" "ends ignored" "hidden absolute ignored"; do
  read -ra args <<< "$modes"
  launch regular 015-exact-path-fixes/fuzz.py "$(($3 + i * 10000))" 150 "${args[@]}"
  i=$((i + 1))
  if ((i % 6 == 0)); then finish 6; fi
done
if [[ -n ${4:-} ]]; then
  for ((i=0; i<9; i++)); do
    launch big 048-named-paths/fuzz_big.py "$(($4 + i * 1000))" 60
  done
  finish 6
fi
