#!/usr/bin/env bash
set -u
command -v dnf >/dev/null 2>&1 || command -v dnf5 >/dev/null 2>&1 || exit 2
[ -e /run/ostree-booted ] && exit 2
[ -s /var/lib/tabify-GalaxyTPS/removed-packages.txt ] && exit 0
exit 1
