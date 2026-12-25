#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
f="$SYS_STATE/games.installed"; [ -s "$f" ] || { log "nothing to remove"; exit 0; }
run "$PM" remove -y $(sort -u "$f"); [ "$DRY" = 1 ] || rm -f "$f"
