#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
# One transaction for everything VLC needs. The codec packages are optional, so the skip option
# is used when they are included; VLC itself is checked afterwards.
want=""; was_missing=0
if ! pkg_installed vlc; then want="vlc"; was_missing=1; fi
if pkg_installed rpmfusion-free-release; then
    log "RPM Fusion is enabled: adding the full codec packages"
    want="$want libavcodec-freeworld vlc-plugins-freeworld"
fi
if [ -n "$want" ]; then
    run "$PM" install -y $PM_SKIP $want || warn "the package manager reported a problem (continuing if VLC is present)"
    if [ "$DRY" != 1 ]; then
        pkg_installed vlc || die "VLC could not be installed"
        if [ "$was_missing" = 1 ]; then ensure_state; touch "$SYS_STATE/vlc.installed"; fi   # revert removes VLC only if we installed it
    fi
fi
cache=$(opt cache 3000); rec=$(opt reconnect yes)
[ "$cache" = leave ] && [ "$rec" != yes ] && exit 0
if pgrep -x vlc >/dev/null 2>&1; then
    warn "VLC is open: close it and run this step again to apply the settings"; exit 0
fi
rc="$TABPRO_HOME/.config/vlc/vlcrc"
if [ ! -f "$rc" ] && [ "$DRY" != 1 ]; then
    log "creating VLC's settings file"
    as_user timeout 25 cvlc -I dummy --no-video --quiet vlc://quit >/dev/null 2>&1 || true
fi
if [ "$DRY" = 1 ]; then log "[preview] would set network-caching=$cache and http-reconnect in $rc"; exit 0; fi
[ -f "$rc" ] || { warn "VLC created no settings file; set the options in Tools > Preferences instead"; exit 0; }
[ -e "$rc.bak-wizard" ] || { cp -a "$rc" "$rc.bak-wizard"; chown "$TABPRO_USER" "$rc.bak-wizard" 2>/dev/null || true; }
setkey() { # key value
    if grep -qE "^#?$1=" "$rc"; then sed -i -E "s|^#?$1=.*|$1=$2|" "$rc"; else warn "$1 not found in vlcrc; skipped"; fi
}
[ "$cache" != leave ] && setkey network-caching "$cache"
[ "$rec" = yes ] && setkey http-reconnect 1
chown "$TABPRO_USER" "$rc" 2>/dev/null || true
log "done"
