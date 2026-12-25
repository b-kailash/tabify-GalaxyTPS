#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
sel=$(opt services wait-online,raid)
units=""
has_item "$sel" wait-online && units="$units NetworkManager-wait-online.service"
has_item "$sel" raid && units="$units mdmonitor.service raid-check.timer"
has_item "$sel" modem && units="$units ModemManager.service"
mkdir -p "$SYS_STATE"
for u in $units; do
    if systemctl is-enabled "$u" >/dev/null 2>&1; then
        run systemctl disable --now "$u" 2>&1 | sed 's/^/    /'
        [ "$DRY" = 1 ] || echo "$u" >> "$SYS_STATE/disabled-services.list"
    else
        log "$u is not enabled; skipping"
    fi
done
log "done"
