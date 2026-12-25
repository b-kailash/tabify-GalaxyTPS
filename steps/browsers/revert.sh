#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
if [ -f "$SYS_STATE/firefox.removed" ]; then run "$PM" install -y firefox; [ "$DRY" = 1 ] || rm -f "$SYS_STATE/firefox.removed"; fi
pkg_installed google-chrome-stable && run "$PM" remove -y google-chrome-stable
log "done"
