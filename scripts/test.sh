#!/bin/sh
set -eu

# The comparison tests skip missing reference tools when run directly with Cargo.
rg --version
ast-grep --version
case "$TEST_BUDGET_SECONDS" in
  *[!0-9]*|'') echo "Expected a positive integer in TEST_BUDGET_SECONDS" >&2; exit 1 ;;
esac
test "$TEST_BUDGET_SECONDS" -gt 0 || { echo "Expected a positive TEST_BUDGET_SECONDS" >&2; exit 1; }

# Nextest reads the time limit from TOML and does not expand environment variables.
config=$(mktemp -d)
trap 'rm -f "$config/nextest.toml"; rmdir "$config"' EXIT
printf '[profile.default]\nslow-timeout = { period = "%ss", terminate-after = 1 }\n' \
  "$TEST_BUDGET_SECONDS" > "$config/nextest.toml"
cargo nextest run --config-file "$config/nextest.toml" --locked --workspace --no-fail-fast
