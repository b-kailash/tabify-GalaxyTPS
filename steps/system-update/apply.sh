#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
run "$PM" upgrade -y --refresh
log "done. Reboot when convenient so a new kernel is used."
