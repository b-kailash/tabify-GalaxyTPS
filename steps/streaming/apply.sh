#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
sel=$(opt services netflix,prime)
b=""; for c in google-chrome-stable google-chrome chromium chromium-browser microsoft-edge-stable brave-browser; do have $c && b=$c && break; done
[ -n "$b" ] || die "no Chromium-based browser found; install Google Chrome first (the Browsers step)"
case "$b" in chromium*) warn "plain Chromium usually lacks Widevine; Netflix may refuse to play. Google Chrome is recommended." ;; esac
A="$TABPRO_HOME/.local/share/applications"; I="$TABPRO_HOME/.local/share/icons/hicolor/scalable/apps"
[ "$DRY" = 1 ] || { mkdir -p "$A" "$I"; }
mk() { # id name url icon wmclass
    log "creating the $2 launcher (browser: $b)"
    [ "$DRY" = 1 ] && return 0
    cp "$TABPRO_FIX_DIR/icons/$4.svg" "$I/$4.svg"
    cat > "$A/$1.desktop" <<EOT
[Desktop Entry]
Type=Application
Name=$2
Comment=$2 in a $b app window
Exec=$b --ozone-platform-hint=auto --app=$3
Icon=$4
Terminal=false
Categories=AudioVideo;Video;
StartupWMClass=$5
EOT
}
has_item "$sel" netflix && mk web-netflix Netflix https://www.netflix.com/browse web-netflix chrome-www.netflix.com__browse-Default
has_item "$sel" prime   && mk web-primevideo "Prime Video" https://www.primevideo.com/ web-primevideo chrome-www.primevideo.com__-Default
[ "$DRY" = 1 ] || { update-desktop-database "$A" 2>/dev/null || true; chown -R "$TABPRO_USER" "$A" "$I" 2>/dev/null || true; }
log "done"
