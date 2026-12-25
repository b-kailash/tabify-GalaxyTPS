#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
uuid=gjsosk@vishram1123.com; SD=$(user_state_dir); A=org.gnome.desktop.a11y.applications
as_user gnome-extensions disable "$uuid" 2>/dev/null || true
run rm -rf "$TABPRO_HOME/.local/share/gnome-shell/extensions/$uuid"
cur=$(gs_get org.gnome.shell enabled-extensions)
case "$cur" in *"$uuid"*)
    new=$(python3 -I -c 'import ast,sys; l=[x for x in ast.literal_eval(sys.argv[1].replace("@as ","")) if x!=sys.argv[2]]; print(l)' "$cur" "$uuid")
    gs_set org.gnome.shell enabled-extensions "$new" ;;
esac
prev=false; [ -f "$SD/osk.prev" ] && prev=$(cat "$SD/osk.prev")
gs_set $A screen-keyboard-enabled "$prev"
[ "$DRY" = 1 ] || rm -f "$SD/osk.prev"
log "keyboard extension removed; built-in keyboard set back to $prev"
