#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
S=org.freedesktop.Tracker3.Miner.Files; f="$(user_state_dir)/indexing.prev"
[ -s "$f" ] || { log "no saved values"; exit 0; }
while IFS=$'\t' read -r k v; do [ -n "$k" ] && gs_set $S "$k" "$v"; done < "$f"
[ "$DRY" = 1 ] || rm -f "$f"
log "restored the previous indexing settings"
