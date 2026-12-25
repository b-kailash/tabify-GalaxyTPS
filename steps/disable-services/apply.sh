#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
sel=$(opt services wait-online,raid)
units=""
has_item "$sel" wait-online && units="$units NetworkManager-wait-online.service"
if has_item "$sel" raid; then
    # software RAID monitoring is the only thing that reports a failing array: keep it when arrays exist
    if grep -qE '^md[0-9]+ : active' /proc/mdstat 2>/dev/null; then
        warn "software RAID arrays are active (/proc/mdstat); keeping RAID monitoring enabled"
    else
        units="$units mdmonitor.service raid-check.timer"
    fi
fi
has_item "$sel" modem && units="$units ModemManager.service"
ensure_state
for u in $units; do
    if systemctl is-enabled "$u" >/dev/null 2>&1; then
        run systemctl disable --now "$u" 2>&1 | sed 's/^/    /'
        [ "$DRY" = 1 ] || echo "$u" >> "$SYS_STATE/disabled-services.list"
    else
        log "$u is not enabled; skipping"
    fi
done
log "done"
