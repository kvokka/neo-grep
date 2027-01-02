#!/bin/sh
# Check both link formats at the same path that GitHub Pages serves.
set -eu
cd "$(dirname "$0")"
if ! base=$(yq -e -p toml -oy '.address | capture("^https://[^/]+/(?P<base>[a-zA-Z0-9_-]+)$").base' site.toml); then
  echo "Expected a GitHub Pages project address in site.toml" >&2
  exit 1
fi
./site.sh build
root=$(mktemp -d)
site="$root/$base"
ln -s "$PWD/.vitepress/dist" "$site"
trap 'unlink "$site"; rmdir "$root"' EXIT
status=0
# An unmatched glob only produces a warning in Lychee.
for page in index.html indexes.md; do
  if [ ! -s "$site/$page" ]; then
    echo "Missing or empty site page: $page" >&2
    status=1
  fi
done
if [ -s "$site/index.html" ]; then
  python -B check_install.py "$site/index.html" || status=1
fi
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html,. \
  --fallback-extensions html "$site/**/*.html" || status=1
lychee --offline --no-progress --include-fragments --root-dir "$root" --index-files index.html \
  "$site/**/*.md" || status=1
exit "$status"
