#!/bin/sh
set -eu
tmp=$(cd "${TMPDIR:-/tmp}" && pwd -P)
if [ -d "$HOME/proj/work/t3code" ]; then
  corpus=$(cd "$HOME/proj/work/t3code" && pwd -P)
  case "$tmp/" in "$corpus/"*) echo "Keep TMPDIR outside $corpus" >&2; exit 1 ;; esac
fi
work=$(mktemp -d "$tmp/rss.XXXXXXXX") || { echo "Cannot prepare fresh binary directory" >&2; exit 1; }
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' INT HUP TERM
cache=$PWD
I=$cache/029/idx/t3code/ng
T=$cache/../029/trees/t3code-main
J=$HOME/proj/work/neo-grep/experiments/_data/heldout/juju
export NG_INDEX_DIR="$cache/idx" NG_AUTO_INDEX=0
if [ -f text.current ]; then NG_INDEX_DIR=$(cat text.current); fi
if [ -f semantic.current ]; then
  work029=$(cat semantic.current)
  I=$work029/idx/t3code/ng
  T=$work029/trees/t3code-main
fi

sample() (
  cd "$1"
  export NG_INDEX_DIR="$2"
  shift 2
  row=$("$cache/bin/spawn" "$@") || { echo "spawn failed for $*" >&2; exit 1; }
  echo "$row"
  echo "$row" | awk 'NF != 4 || $4 != "0" {exit 1}' || { echo "RSS failed for $*: $row" >&2; exit 1; }
)
show() {
  for _ in 1 2 3 4 5; do sample "$T" "$I" "$1" search -k 10 "session store expiry"; done > "$work/search"
  awk '{printf "%.0f ", $3/1024}' "$work/search"
  echo "search  $2"
  for _ in 1 2 3 4 5 6 7 8 9; do sample "$J" "$NG_INDEX_DIR" "$1" grep -F 'errors.Capture(err)' domain; done > "$work/grep"
  awk '{printf "%.2f ", $3/1024}' "$work/grep"
  echo "grep  $2"
}
baseline() {
  for _ in 1 2 3 4 5; do sample "$J" "$NG_INDEX_DIR" -n rg -n -F 'errors.Capture(err)' domain; done > "$work/rg"
  awk '{printf "%.2f ", $3/1024}' "$work/rg"
  echo "$1"
}
drop() {
  python3 -c "import os,sys; f=os.open(sys.argv[1],0); os.posix_fadvise(f,0,0,os.POSIX_FADV_DONTNEED)" "$1"
}
N=$cache/ng
show "$N" "as it is"
drop "$N"
show "$N" "pages of the binary dropped, read by faults"
drop "$N"
cat "$N" > /dev/null
show "$N" "dropped, read with cat"
cp "$N" "$work/ng-copy" || { echo "Cannot copy $N for RSS" >&2; exit 1; }
show "$work/ng-copy" "fresh copy"
baseline rg
R=$(command -v rg)
drop "$R"
baseline "rg dropped"
cat "$R" >/dev/null
