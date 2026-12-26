#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
want=$(opt profile balanced)
mkdir -p "$SYS_STATE"
if have tuned-adm; then
    case "$want" in balanced) t=balanced ;; power-saver) t=powersave ;; performance) t=throughput-performance ;; *) die "unknown profile $want" ;; esac
    prev=$(tuned-adm active 2>/dev/null | sed 's/.*: //')
    [ "$DRY" = 1 ] || { [ -f "$SYS_STATE/power-profile.prev" ] || printf 'tuned %s\n' "$prev" > "$SYS_STATE/power-profile.prev"; }
    run tuned-adm profile "$t"
elif have powerprofilesctl; then
    prev=$(as_user powerprofilesctl get)
    [ "$DRY" = 1 ] || { [ -f "$SYS_STATE/power-profile.prev" ] || printf 'ppd %s\n' "$prev" > "$SYS_STATE/power-profile.prev"; }
    run as_user powerprofilesctl set "$want"
else
    die "neither tuned nor power-profiles-daemon is installed"
fi
log "done (was: ${prev:-unknown})"
