#!/bin/sh
# Run the builder at the root even when invoked from docs/.
set -eu
cd "$(dirname "$0")/.."
exec uvx --from "git+https://github.com/kvokka/kvokka-harness-plugins@5ce9357fe97335232ff5c6de132e593f88bea9b4#subdirectory=plugins/project-video" project-site "$@"
