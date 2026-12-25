#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
[ -f "$SYS_STATE/power-profile.prev" ] || { log "no saved profile"; exit 0; }
read -r kind prev < "$SYS_STATE/power-profile.prev"
case "$kind" in tuned) run tuned-adm profile "$prev" ;; ppd) run as_user powerprofilesctl set "$prev" ;; esac
[ "$DRY" = 1 ] || rm -f "$SYS_STATE/power-profile.prev"
log "restored $prev"
