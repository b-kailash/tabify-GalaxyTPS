#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
[ "$(opt style folders)" = leave ] && { log "no change"; exit 0; }
have python3 || die "python3 is required"
SD=$(user_state_dir); [ "$DRY" = 1 ] || mkdir -p "$SD"
python3 -I "$TABPRO_FIX_DIR/grid.py" apply "$SD/app-grid.prev.json" "$DRY"
