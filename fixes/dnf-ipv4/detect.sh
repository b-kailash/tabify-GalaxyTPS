#!/usr/bin/env bash
[ -f /etc/dnf/dnf.conf ] || exit 2
grep -qE '^ip_resolve=4[[:space:]]*$' /etc/dnf/dnf.conf && exit 0
exit 1
