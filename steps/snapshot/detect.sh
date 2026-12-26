#!/usr/bin/env bash
set -u
[ "$(findmnt -no FSTYPE / 2>/dev/null)" = btrfs ] || exit 2
[ -s /var/lib/tabify-GalaxyTPS/snapshots.list ] && exit 0
exit 1
