#!/usr/bin/env bash
# Check both link formats at the same path that GitHub Pages serves.
set -euo pipefail
cd "$(dirname "$0")"
address=$(yq -p toml -oy ".address" site.toml)
if [[ ! $address =~ ^https://[^/]+/([[:alnum:]_-]+)$ ]]; then
  echo "Expected a GitHub Pages project address in site.toml, got $address" >&2
  exit 1
fi
base=${BASH_REMATCH[1]}
./site.sh build
root=$(mktemp -d)
site="$root/$base"
ln -s "$PWD/.vitepress/dist" "$site"
trap 'unlink "$site"; rmdir "$root"' EXIT
status=0
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html,. \
  --fallback-extensions html "$site/**/*.html" || status=1
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html \
  "$site/**/*.md" || status=1
exit "$status"
