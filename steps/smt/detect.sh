#!/usr/bin/env bash
set -u
[ -f /var/lib/tabify-GalaxyTPS/smt.removed ] && exit 0
grep -qw nosmt /proc/cmdline && exit 1
exit 2
