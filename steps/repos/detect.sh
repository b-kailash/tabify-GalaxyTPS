#!/usr/bin/env bash
set -u
command -v dnf >/dev/null 2>&1 || command -v dnf5 >/dev/null 2>&1 || exit 2
[ -e /run/ostree-booted ] && exit 2
rpm -q rpmfusion-free-release >/dev/null 2>&1 && exit 0
flatpak remotes --columns=name 2>/dev/null | grep -qx flathub && exit 0
exit 1
