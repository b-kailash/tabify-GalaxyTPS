#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
I=org.gnome.desktop.interface; SD=$(user_state_dir); prev="$SD/display.prev"
[ "$DRY" = 1 ] || mkdir -p "$SD"
# set SCHEMA KEY VALUE [DIR]: remember the old value (once), then change it if the key exists
setk() {
    local sch="$1" key="$2" val="$3" dir="${4:-}" old
    if [ -n "$dir" ]; then export GSETTINGS_SCHEMA_DIR="$dir:/usr/share/glib-2.0/schemas"; fi
    if as_user ${dir:+GSETTINGS_SCHEMA_DIR="$GSETTINGS_SCHEMA_DIR"} gsettings list-keys "$sch" 2>/dev/null | grep -qx "$key"; then
        old=$(as_user ${dir:+GSETTINGS_SCHEMA_DIR="$GSETTINGS_SCHEMA_DIR"} gsettings get "$sch" "$key")
        if [ "$DRY" = 1 ]; then log "[preview] gsettings set $sch $key $val   (now: $old)"
        else
            grep -q "^${sch}"$'\t'"${key}"$'\t' "$prev" 2>/dev/null || printf '%s\t%s\t%s\t%s\n' "$sch" "$key" "$old" "$dir" >> "$prev"
            as_user ${dir:+GSETTINGS_SCHEMA_DIR="$GSETTINGS_SCHEMA_DIR"} gsettings set "$sch" "$key" "$val"
            log "$key: $old -> $val"
        fi
    else log "$sch $key is not available on this system; skipped"; fi
    unset GSETTINGS_SCHEMA_DIR
}
v=$(opt text_scale 1.25);   [ "$v" != leave ] && setk $I text-scaling-factor "$v"
v=$(opt cursor 32);         [ "$v" != leave ] && setk $I cursor-size "$v"
v=$(opt animations off);    case "$v" in off) setk $I enable-animations false ;; on) setk $I enable-animations true ;; esac
v=$(opt folder_icons large); [ "$v" = large ] && setk org.gnome.nautilus.icon-view default-zoom-level "'large'"
v=$(opt dock_icons leave)
if [ "$v" != leave ]; then
    for d in "$TABPRO_HOME/.local/share/gnome-shell/extensions/dash-to-dock@micxgx.gmail.com/schemas" /usr/share/gnome-shell/extensions/dash-to-dock@micxgx.gmail.com/schemas ""; do
        if [ -z "$d" ] || [ -d "$d" ]; then setk org.gnome.shell.extensions.dash-to-dock dash-max-icon-size "$v" "$d"; break; fi
    done
fi
[ "$DRY" = 1 ] || touch "$prev"
log "done"
