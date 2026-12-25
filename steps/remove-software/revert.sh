#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
rec="$SYS_STATE/removed-packages.txt"; [ -s "$rec" ] || { log "nothing recorded to reinstall"; exit 0; }
log "reinstalling what this step removed: $(tr '\n' ' ' < "$rec")"
run "$PM" install -y $PM_SKIP $(cat "$rec")
[ "$DRY" = 1 ] || rm -f "$rec"
