#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
[ "$DRY" = 1 ] && { log "[preview] would remove the tabify-GalaxyTPS block from /etc/dnf/dnf.conf"; exit 0; }
sed -i '/^# tabify-GalaxyTPS begin/,/^# tabify-GalaxyTPS end/d' /etc/dnf/dnf.conf
sed -i 's/^#tabpro-disabled# //' /etc/dnf/dnf.conf        # put back any line the step had parked
log "removed the tabify-GalaxyTPS block from /etc/dnf/dnf.conf"
