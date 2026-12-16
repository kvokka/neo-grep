#!/bin/sh
# named.sh RG AB NG...: files that the user names, from 5 bytes to 200 MB, ripgrep without huge pages against each NG with ab.c.
# The large ones are made of a changelog and of src/grep.rs; `one line` is the source map of monaco in orchard.
X=$(cd "$(dirname "$0")/.." && pwd); D=$X/_cache/048/big; H=$X/_data/heldout
rg=$1 ab=$2; shift 2; ngs=$*
mkdir -p "$D"; printf 'fn a\n' > "$D/5B.txt"
for mb in 2 20 200; do [ -e "$D/${mb}MB.txt" ] || python3 -c '
import sys
text = b"".join(open(name, "rb").read() for name in sys.argv[3:]); size = int(sys.argv[2]) * 1000000
open(sys.argv[1], "wb").write((text * (size // len(text) + 1))[:size])' "$D/${mb}MB.txt" $mb "$H/flow/CHANGELOG.md" "$X/../src/grep.rs"; done
ln -sf "$H/OrchardCore/src/OrchardCore.Modules/OrchardCore.Resources/wwwroot/Scripts/monaco-esm/monaco-loader.js.map" "$D/one-line.map"
cd "$D" || exit
row() { title=$1 rounds=$2; shift 2; echo "## $title"; set -- "$@"; args=$*; line=""; for ng in $ngs; do line="$line -- $ng grep $args"; done; flock "$X/_cache/heavy.lock" "$ab" -n $rounds $rg -n $args $line | cut -c1-110; }
row "5 bytes, fn" 1000 fn 5B.txt
row "2 MB, no match" 200 zzzq 2MB.txt
row "20 MB, no match" 100 zzzq 20MB.txt
row "20 MB, 620 matches" 100 Worker 20MB.txt
row "20 MB, -c, many matches" 60 -c pull 20MB.txt
row "20 MB, many matches" 60 pull 20MB.txt
row "200 MB, no match" 30 zzzq 200MB.txt
row "one line of 13 MB, no match" 100 -w ZZZQ one-line.map
row "one line of 13 MB, printed" 100 -w Zone one-line.map
row "three small files" 200 fn 5B.txt "$H/OpenTripPlanner/pom.xml" "$H/flow/CHANGELOG.md"
