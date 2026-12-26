#!/usr/bin/env bash
# Builds the release tarball: dist/tabify-GalaxyTPS.tar.gz (top folder tabify-GalaxyTPS/) and dist/SHA256SUMS.
# It packs what git archive would: the committed files minus the development files listed in .gitattributes.
#   tools/build-release.sh [OUTDIR]              the committed state (HEAD); what the release workflow uses
#   tools/build-release.sh --worktree [OUTDIR]   the working tree too (new files included), for trying it out
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
worktree=0
if [ "${1:-}" = "--worktree" ]; then worktree=1; shift; fi
out=${1:-dist}
mkdir -p "$out"

tree=HEAD
if [ "$worktree" = 1 ]; then
    idx=$(mktemp)
    trap 'rm -f "$idx"' EXIT
    export GIT_INDEX_FILE=$idx
    git read-tree HEAD
    git add -A
    # the checkout may not track the executable bit; these two must keep it
    git update-index --chmod=+x install.sh tools/build-release.sh 2>/dev/null || true
    tree=$(git write-tree)
    unset GIT_INDEX_FILE
fi

git archive --format=tar --prefix=tabify-GalaxyTPS/ "$tree" | gzip -n > "$out/tabify-GalaxyTPS.tar.gz"
(cd "$out" && sha256sum tabify-GalaxyTPS.tar.gz > SHA256SUMS)
echo "built $out/tabify-GalaxyTPS.tar.gz ($(du -h "$out/tabify-GalaxyTPS.tar.gz" | cut -f1))"
