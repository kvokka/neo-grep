#!/bin/sh
# Run the builder at the root even when invoked from docs/.
set -eu
cd "$(dirname "$0")/.."
# The Pages job starts with a fresh checkout. The command reference builds ng with its models.
if [ "${GITHUB_EVENT_NAME:-}" = push ] && [ "${1:-}" = build ]; then
    sh scripts/fetch-models.sh
fi
exec uvx --from "git+https://github.com/kvokka/kvokka-harness-plugins@5ce9357fe97335232ff5c6de132e593f88bea9b4#subdirectory=plugins/project-video" project-site "$@"
