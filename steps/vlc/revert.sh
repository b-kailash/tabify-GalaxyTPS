#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
rc="$TABPRO_HOME/.config/vlc/vlcrc"
if [ -f "$rc.bak-wizard" ] && ! pgrep -x vlc >/dev/null 2>&1; then run cp -a "$rc.bak-wizard" "$rc"; fi
if [ -f "$SYS_STATE/vlc.installed" ]; then
    pkg_installed vlc && run "$PM" remove -y vlc
    [ "$DRY" = 1 ] || rm -f "$SYS_STATE/vlc.installed"
else
    pkg_installed vlc && log "VLC was not installed by this wizard; keeping it"
fi
log "done"
