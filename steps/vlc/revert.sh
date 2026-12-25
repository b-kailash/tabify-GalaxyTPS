#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
rc="$TABPRO_HOME/.config/vlc/vlcrc"
if [ -f "$rc.bak-wizard" ] && ! pgrep -x vlc >/dev/null 2>&1; then run cp -a "$rc.bak-wizard" "$rc"; fi
pkg_installed vlc && run "$PM" remove -y vlc
log "done"
