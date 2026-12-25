#!/bin/sh
set -eu
fetch() {
  for file in model.safetensors tokenizer.json; do
    mkdir -p "models/$1"
    tmp=$(mktemp "models/$1/$file.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    curl -fsSL --max-time 120 --retry 2 --retry-max-time 180 -o "$tmp" "https://huggingface.co/minishlab/$1/resolve/$2/$file"
    mv "$tmp" "models/$1/$file"
    trap - EXIT
  done
}
fetch shimmer 5340bba846fb05cd1f1b8f027f2659f5fdbf2f06
fetch blink-code-16M-int8 fab6ed20c9564d7c2b285cabcb977b21544bcd2c
