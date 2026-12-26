#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
f="$SYS_STATE/disabled-services.list"; [ -s "$f" ] || { log "nothing to re-enable"; exit 0; }
sort -u "$f" | while read -r u; do run systemctl enable --now "$u" 2>&1 | sed 's/^/    /'; done
[ "$DRY" = 1 ] || rm -f "$f"
log "re-enabled"
