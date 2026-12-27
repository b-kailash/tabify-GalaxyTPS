#!/usr/bin/env bash
# Succeeds only when a commit (default: $GITHUB_SHA, else HEAD) is on origin/main, so a release cannot be cut from a
# side branch. Needs the full history: the release workflow checks out with fetch-depth 0.
set -euo pipefail
sha=${1:-${GITHUB_SHA:-HEAD}}
git rev-parse --verify -q "$sha^{commit}" >/dev/null || { echo "unknown commit: $sha" >&2; exit 2; }
branches=$(git branch -r --contains "$sha")           # a variable, not a pipe: grep -q exiting early would end the pipe with SIGPIPE
if printf '%s\n' "$branches" | grep -Eq '^[[:space:]]*origin/main$'; then
    exit 0
fi
echo "$sha is not on origin/main: tag a commit that has been merged to main" >&2
exit 1
