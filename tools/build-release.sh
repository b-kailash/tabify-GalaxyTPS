#!/usr/bin/env bash
# Builds the release tarball: dist/tabify-GalaxyTPS.tar.gz (top folder tabify-GalaxyTPS/) and dist/SHA256SUMS.
# It packs what git archive would: the committed files minus the development files listed in .gitattributes.
#   tools/build-release.sh [OUTDIR]              the committed state (HEAD); what the release workflow uses
#   tools/build-release.sh --worktree [OUTDIR]   the working tree too (new files included), for trying it out
set -euo pipefail
caller=$PWD
cd "$(dirname "${BASH_SOURCE[0]}")/.."
worktree=0
if [ "${1:-}" = "--worktree" ]; then worktree=1; shift; fi
out=${1:-dist}
# a relative OUTDIR is relative to where the script was called from, not to the repository
case "$out" in /*) ;; *) out=$caller/$out ;; esac
out=$(realpath -m -- "$out")
root=$(realpath -m -- "$(git rev-parse --show-toplevel)")
# an output folder that is the repository itself, or holds tracked files, would be dropped from the archive (or packed)
if [ "$out" = "$root" ]; then echo "OUTDIR must not be the repository folder: $out" >&2; exit 2; fi
case "$out" in "$root"/*)
    if [ -n "$(git ls-files -- "${out#"$root"/}")" ]; then echo "OUTDIR holds tracked files: $out" >&2; exit 2; fi ;;
esac
mkdir -p "$out"

tree=HEAD
if [ "$worktree" = 1 ]; then
    idx=$(mktemp)
    trap 'rm -f "$idx"' EXIT
    export GIT_INDEX_FILE=$idx
    git read-tree HEAD
    git add -A
    # never pack the output folder itself (an earlier build, or a custom OUTDIR inside the checkout); a folder
    # outside the repository is never named to git
    case "$out" in "$root"/*) git rm -r -q --cached --ignore-unmatch -- "${out#"$root"/}" ;; esac
    # the checkout may not track the executable bit; these two must keep it
    git update-index --chmod=+x install.sh tools/build-release.sh 2>/dev/null || true
    tree=$(git write-tree)
    unset GIT_INDEX_FILE
fi

# a VERSION file travels in the tarball so install.sh can record it
version=$(git describe --tags --always 2>/dev/null || echo dev)
vdir=$(mktemp -d)
printf '%s\n' "$version" > "$vdir/VERSION"
trap 'rm -rf "$vdir"; [ -z "${idx:-}" ] || rm -f "$idx"' EXIT
git archive --format=tar --prefix=tabify-GalaxyTPS/ --add-file="$vdir/VERSION" "$tree" | gzip -n > "$out/tabify-GalaxyTPS.tar.gz"
(cd "$out" && sha256sum tabify-GalaxyTPS.tar.gz > SHA256SUMS)
echo "built $out/tabify-GalaxyTPS.tar.gz ($(du -h "$out/tabify-GalaxyTPS.tar.gz" | cut -f1))"
