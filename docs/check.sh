#!/usr/bin/env bash
# Check both link formats at the same path that GitHub Pages serves.
set -euo pipefail
cd "$(dirname "$0")"
./site.sh build
base=/$(yq -p toml -oy ".name" site.toml)
root=$(mktemp -d)
site="$root$base"
ln -s "$PWD/.vitepress/dist" "$site"
trap 'unlink "$site"; rmdir "$root"' EXIT
status=0
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html,. \
  --fallback-extensions html "$site/**/*.html" || status=1
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html \
  "$site/**/*.md" || status=1
exit "$status"
