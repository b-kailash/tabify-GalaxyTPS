#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
prev="$(user_state_dir)/display.prev"; [ -f "$prev" ] || { log "no saved values"; exit 0; }
while IFS=$'\t' read -r sch key old dir; do
    [ -n "$sch" ] || continue
    if [ "$DRY" = 1 ]; then log "[preview] restore $sch $key = $old"; continue; fi
    as_user ${dir:+GSETTINGS_SCHEMA_DIR="$dir:/usr/share/glib-2.0/schemas"} gsettings set "$sch" "$key" "$old" && log "$key restored to $old"
done < "$prev"
[ "$DRY" = 1 ] || rm -f "$prev"
