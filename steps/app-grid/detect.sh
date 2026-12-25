#!/usr/bin/env bash
set -u
command -v gsettings >/dev/null 2>&1 && command -v gnome-shell >/dev/null 2>&1 || exit 2
[ -f "$HOME/.local/state/tabify-GalaxyTPS/app-grid.prev.json" ] && exit 0
exit 1
