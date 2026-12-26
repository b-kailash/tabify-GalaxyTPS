#!/usr/bin/env bash
set -u
command -v tuned-adm >/dev/null 2>&1 || command -v powerprofilesctl >/dev/null 2>&1 || exit 2
[ -f /var/lib/tabify-GalaxyTPS/power-profile.prev ] && exit 0
exit 1
