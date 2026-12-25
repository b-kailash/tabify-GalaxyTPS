#!/usr/bin/env bash
set -u
[ -f /var/lib/tabify-GalaxyTPS/disabled-services.list ] && exit 0
for u in NetworkManager-wait-online.service mdmonitor.service raid-check.timer ModemManager.service; do
    systemctl is-enabled "$u" >/dev/null 2>&1 && exit 1
done
exit 2
