#!/bin/sh
set -eu

for tool in curl mkdir mktemp mv rm; do
  if ! command -v "$tool" >/dev/null; then
    echo "Missing $tool. Install it on PATH and retry mise run fetch-models." >&2
    exit 1
  fi
done

interrupt() {
  trap '' INT TERM HUP
  if [ -n "$transfer" ]; then
    kill "$transfer" 2>/dev/null || :
    wait "$transfer" 2>/dev/null || :
  fi
  exit "$1"
}

fetch() {
  mkdir -p "models/$1"
  for file in model.safetensors tokenizer.json; do
    transfer=
    tmp=$(mktemp "models/$1/$file.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    trap 'interrupt 130' INT
    trap 'interrupt 143' TERM
    trap 'interrupt 129' HUP
    # A shell can handle signals during wait, but defers traps for a foreground curl.
    curl -fsSL --max-time 120 --retry 2 --retry-max-time 180 -o "$tmp" "https://huggingface.co/minishlab/$1/resolve/$2/$file" &
    transfer=$!
    wait "$transfer"
    transfer=
    mv "$tmp" "models/$1/$file"
    trap - EXIT INT TERM HUP
  done
}
fetch shimmer 5340bba846fb05cd1f1b8f027f2659f5fdbf2f06
fetch blink-code-16M-int8 fab6ed20c9564d7c2b285cabcb977b21544bcd2c
