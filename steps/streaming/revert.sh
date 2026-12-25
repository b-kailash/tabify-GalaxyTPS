#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
for n in web-netflix web-primevideo; do
    run rm -f "$TABPRO_HOME/.local/share/applications/$n.desktop" "$TABPRO_HOME/.local/share/icons/hicolor/scalable/apps/$n.svg"
done
log "launchers removed"
