#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
if [ -f "$SYS_STATE/firefox.removed" ]; then run "$PM" install -y firefox; [ "$DRY" = 1 ] || rm -f "$SYS_STATE/firefox.removed"; fi
if [ -f "$SYS_STATE/chrome.installed" ]; then
    pkg_installed google-chrome-stable && run "$PM" remove -y google-chrome-stable
    [ "$DRY" = 1 ] || rm -f "$SYS_STATE/chrome.installed"
else
    pkg_installed google-chrome-stable && log "Google Chrome was not installed by this wizard; keeping it"
fi
log "done"
