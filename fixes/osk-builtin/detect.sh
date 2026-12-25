#!/usr/bin/env bash
set -u
have() { command -v "$1" >/dev/null 2>&1; }
have gsettings || exit 2
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
gsettings list-keys org.gnome.desktop.a11y.applications 2>/dev/null | grep -qx screen-keyboard-enabled || exit 2
[ "$(gsettings get org.gnome.desktop.a11y.applications screen-keyboard-enabled)" = true ] || exit 1
if have gnome-extensions && gnome-extensions list --enabled 2>/dev/null | grep -qx 'gjsosk@vishram1123.com'; then exit 1; fi
exit 0
