#!/bin/sh
set -eu
X=$(cd "$(dirname "$0")/.." && pwd)
exec bash "$X/047-final-measurement/batches.sh" "$1" named "$2" "$3" "$4"
