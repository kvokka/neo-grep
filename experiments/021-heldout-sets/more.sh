#!/bin/sh
# Second-relevant search: more.sh <repo dir> <regex> [rg flags]: definitions and lines that match, without generated mocks.
cd "$1" || exit; re=$2; shift 2
echo "## $re"; rg --no-config -n --hidden -g '!.git' -g '!*_mock_test.go' -g '!**/mocks/**' -g '!testcharms/charm-repo/**' -M 170 --max-count 4 "$@" -e "$re" . | cut -c1-210 | head -"${N:-12}"
