#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
rec="$SYS_STATE/removed-packages.txt"; [ -s "$rec" ] || { log "nothing recorded to reinstall"; exit 0; }
log "reinstalling what this step removed: $(tr '\n' ' ' < "$rec")"
mapfile -t pkgs < "$rec"
# shellcheck disable=SC2086  # PM_SKIP is a list of options, split on purpose
run "$PM" install -y $PM_SKIP "${pkgs[@]}"
[ "$DRY" = 1 ] || rm -f "$rec"
