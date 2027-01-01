#!/bin/sh
set -e
cd ~/proj/work/t3code
for _ in 1 2 3 4 5 6 7; do rm -rf "${NG_INDEX_DIR:?}"/*; "$SPAWN" "$NG" index --only text; done
echo all parts
for _ in 1 2 3 4 5 6 7; do rm -rf "${NG_INDEX_DIR:?}"/*; "$SPAWN" "$NG" index --only text --hidden --no-ignore; done
ls -l "${NG_INDEX_DIR:?}"
for d in juju OpenTripPlanner iggy galaxy gravitino velox OrchardCore flow; do cd "$X/_data/heldout/$d"; git status --short | head -3; git rev-parse --short HEAD; "$SPAWN" "$NG" index --only text; done
