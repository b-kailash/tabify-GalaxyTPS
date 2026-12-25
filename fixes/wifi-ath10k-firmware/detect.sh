#!/usr/bin/env bash
set -u
TABPRO_FIX_DIR=$(cd "$(dirname "$0")" && pwd)
. "$TABPRO_FIX_DIR/lib.sh"
has_qca6174 || exit 2
for f in $ATH_FILES; do matches_expected "$ATH_DIR/$f" || exit 1; done
exit 0
