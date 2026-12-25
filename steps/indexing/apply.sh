#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
S=org.freedesktop.Tracker3.Miner.Files; mode=$(opt mode folders)
[ "$mode" = leave ] && { log "no change"; exit 0; }
SD=$(user_state_dir); mkdir -p "$SD"
if [ "$DRY" != 1 ] && [ ! -f "$SD/indexing.prev" ]; then
    for k in index-recursive-directories index-single-directories index-on-battery throttle; do
        gs_has $S $k && printf '%s\t%s\n' "$k" "$(gs_get $S $k)" >> "$SD/indexing.prev"
    done
    : >> "$SD/indexing.prev"
fi
if [ "$mode" = off ]; then
    gs_set $S index-recursive-directories "[]"; gs_has $S index-single-directories && gs_set $S index-single-directories "[]"
else
    gs_set $S index-recursive-directories "['&DESKTOP','&DOCUMENTS','&MUSIC','&PICTURES','&VIDEOS']"
    gs_has $S index-on-battery && gs_set $S index-on-battery false
    gs_has $S throttle && gs_set $S throttle 10
fi
[ "$DRY" = 1 ] || { systemctl --user restart localsearch-3.service 2>/dev/null || systemctl --user restart tracker-miner-fs-3.service 2>/dev/null || true; }
log "done"
