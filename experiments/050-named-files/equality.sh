#!/bin/sh
set -eu
# equality.sh NG: fuzz_named.py, and the fuzzers of 015 and 048 as in 048/equality.sh with other seeds. ripgrep 16 must be on PATH.
X=$(cd "$(dirname "$0")/.." && pwd)
NG=$1
sh "$X/050-named-files/fuzz.sh" "$NG" 40000000 48 110
exec bash "$X/047-final-measurement/batches.sh" "$NG" regular 13000000 31000
