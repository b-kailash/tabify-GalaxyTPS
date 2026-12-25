#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; user_session_env
[ "$(id -u)" -ne 0 ] || die "run as the desktop user, not root"
state="${XDG_STATE_HOME:-$HOME/.local/state}/tabpro-fixes"; mkdir -p "$state"
CONFLICTS="gjsosk@vishram1123.com"
for ext in $CONFLICTS; do
    if have gnome-extensions && gnome-extensions list --enabled 2>/dev/null | grep -qx "$ext"; then
        log "disabling conflicting extension: $ext"
        gnome-extensions disable "$ext"
        grep -qx "$ext" "$state/osk-disabled" 2>/dev/null || echo "$ext" >> "$state/osk-disabled"
    fi
done
gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true
sleep 1
[ "$(gsettings get org.gnome.desktop.a11y.applications screen-keyboard-enabled)" = true ] \
    || die "the setting reverted itself (another extension may be forcing it off)"
log "done: tap any text field and the keyboard should appear"
