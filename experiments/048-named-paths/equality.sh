#!/bin/sh
set -eu
# equality.sh NG: the fuzzer of 015 in the modes of 047, with other seeds, and fuzz_big.py. ripgrep 16 must be on PATH.
X=$(cd "$(dirname "$0")/.." && pwd)
NG=$1
exec bash "$X/047-final-measurement/batches.sh" "$NG" regular 10000000 1000
