#!/usr/bin/env bash
set -u
command -v gsettings >/dev/null 2>&1 || exit 2
gsettings list-schemas 2>/dev/null | grep -qx org.freedesktop.Tracker3.Miner.Files || exit 2
[ -f "$HOME/.local/state/tabify-GalaxyTPS/indexing.prev" ] && exit 0
exit 1
