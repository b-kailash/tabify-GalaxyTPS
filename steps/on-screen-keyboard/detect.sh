#!/usr/bin/env bash
set -u
command -v gnome-shell >/dev/null 2>&1 || exit 2
[ -d "$HOME/.local/share/gnome-shell/extensions/gjsosk@vishram1123.com" ] && exit 0
[ "$(gsettings get org.gnome.desktop.a11y.applications screen-keyboard-enabled 2>/dev/null)" = true ] && exit 0
exit 1
