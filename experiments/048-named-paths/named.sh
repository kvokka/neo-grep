#!/usr/bin/env bash
set -euo pipefail
# named.sh RG AB NG...: files that the user names, from 5 bytes to 200 MB, ripgrep without huge pages against each NG with ab.c.
# The large ones are made of a changelog and of src/grep.rs; `one line` is the source map of monaco in orchard.
X=$(cd "$(dirname "$0")/.." && pwd); D=$(mktemp -d); H=$X/_data/heldout
trap 'rm -rf -- "$D"' EXIT
trap 'exit 1' HUP INT TERM
rg=$1 ab=$2; shift 2; ngs=("$@")
python3 "$X/048-named-paths/named_text.py" "$D" || exit 1
ln -s "$H/OrchardCore/src/OrchardCore.Modules/OrchardCore.Resources/wwwroot/Scripts/monaco-esm/monaco-loader.js.map" "$D/one-line.map"
cd "$D" || exit
row() {
  title=$1 rounds=$2; shift 2
  echo "## $title"
  line=()
  for ng in "${ngs[@]}"; do line+=(-- "$ng" grep "$@"); done
  flock "$X/_cache/heavy.lock" "$ab" -n "$rounds" "$rg" -n "$@" "${line[@]}" | cut -c1-110
}
row "5 bytes, fn" 1000 fn 5B.txt
row "2 MB, no match" 200 zzzq 2MB.txt
row "20 MB, no match" 100 zzzq 20MB.txt
row "20 MB, some matches" 100 Worker 20MB.txt
row "20 MB, -c, many matches" 60 -c pull 20MB.txt
row "20 MB, many matches" 60 pull 20MB.txt
row "200 MB, no match" 30 zzzq 200MB.txt
row "one line of 13 MB, no match" 100 -w ZZZQ one-line.map
row "one line of 13 MB, printed" 100 -w Zone one-line.map
row "three small files" 200 fn 5B.txt "$H/OpenTripPlanner/pom.xml" "$H/flow/CHANGELOG.md"
