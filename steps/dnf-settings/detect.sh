#!/usr/bin/env bash
set -u
[ -f /etc/dnf/dnf.conf ] || exit 2
grep -q '^# tabify-GalaxyTPS begin' /etc/dnf/dnf.conf && exit 0
exit 1
