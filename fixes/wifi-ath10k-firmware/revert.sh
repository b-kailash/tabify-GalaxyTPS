#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
. "$TABPRO_FIX_DIR/lib.sh"
for f in $ATH_FILES; do
    if [ -e "$ATH_BACKUP/$f" ]; then
        install -m0644 "$ATH_BACKUP/$f" "$ATH_DIR/$f"; log "restored original $f"
    else
        rm -f "$ATH_DIR/$f"; log "removed $f"
    fi
    rm -f "$ATH_BACKUP/$f"
done
rmdir "$ATH_BACKUP" 2>/dev/null || true
log "done. Fedora's own firmware files are untouched."
