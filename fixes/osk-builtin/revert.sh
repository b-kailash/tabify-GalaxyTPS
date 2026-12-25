#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; user_session_env
state="${XDG_STATE_HOME:-$HOME/.local/state}/tabpro-fixes"
gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled false
if [ -f "$state/osk-disabled" ]; then
    while read -r ext; do
        [ -n "$ext" ] && { log "re-enabling extension: $ext"; gnome-extensions enable "$ext" || true; }
    done < "$state/osk-disabled"
    rm -f "$state/osk-disabled"
fi
