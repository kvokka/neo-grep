#!/bin/sh
set -eu

for tool in curl mkdir mktemp mv rm sha256sum; do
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
    digest=$3
    if [ "$file" = tokenizer.json ]; then
      digest=$4
    fi
    if ! printf '%s  %s\n' "$digest" "$tmp" | sha256sum -c - >/dev/null; then
      echo "Invalid download for models/$1/$file. Check the connection and retry mise run fetch-models." >&2
      exit 1
    fi
    mv "$tmp" "models/$1/$file"
    trap - EXIT INT TERM HUP
  done
}
# Revision, then SHA-256 of model.safetensors and tokenizer.json at that revision.
fetch shimmer 5340bba846fb05cd1f1b8f027f2659f5fdbf2f06 \
  19c678d93f5680294327eb08cd33d25c96c8393344e7097d7833cb039a187f5d \
  dbe21f216e39951df09e272ebf6627eaea54c9ccc1a3a0ea5c48ba6b6f6c0a35
fetch blink-code-16M-int8 fab6ed20c9564d7c2b285cabcb977b21544bcd2c \
  afaf3ca9c7b23fe7f15f2b815b3c506f2aa2440c0d0482a2d5c2e453c09aa625 \
  e045b2a8f3fefb32d2a3e3a0b50ef7c9bfa019387513d80cbb17bc4368d964d1
