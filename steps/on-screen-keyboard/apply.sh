#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
mode=$(opt mode extension); uuid=gjsosk@vishram1123.com
A=org.gnome.desktop.a11y.applications; SD=$(user_state_dir)
[ "$mode" = leave ] && { log "no change"; exit 0; }
have gnome-shell || die "GNOME Shell is not installed"
if [ "$DRY" != 1 ]; then
    mkdir -p "$SD"; [ -f "$SD/osk.prev" ] || echo "$(gs_get $A screen-keyboard-enabled)" > "$SD/osk.prev"
fi
if [ "$mode" = builtin ]; then
    gs_set $A screen-keyboard-enabled true
    log "built-in keyboard enabled. It shows when you tap a text field."; exit 0
fi
have curl || die "curl is needed to download the extension"; have gnome-extensions || die "gnome-extensions tool is missing"
major=$(gnome_shell_major); [ -n "$major" ] || die "cannot tell the GNOME Shell version"
log "GNOME Shell $major: asking extensions.gnome.org for $uuid"
info=$(curl -fsS --max-time 30 "https://extensions.gnome.org/extension-info/?uuid=$uuid&shell_version=$major") || die "could not reach extensions.gnome.org"
url=$(printf '%s' "$info" | python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("download_url",""))')
supported=$(printf '%s' "$info" | python3 -I -c 'import json,sys; print("yes" if sys.argv[1] in json.load(sys.stdin).get("shell_version_map",{}) else "no")' "$major")
[ -n "$url" ] || die "extensions.gnome.org has no download for this extension"
[ "$supported" = yes ] || warn "this extension does not list GNOME $major as supported; a compatibility patch will be applied (unofficial)"
if [ "$DRY" = 1 ]; then log "[preview] would download https://extensions.gnome.org$url, install it, patch it if needed, and enable it"; exit 0; fi
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
curl -fsSL --max-time 120 -o "$tmp/ext.zip" "https://extensions.gnome.org$url" || die "download failed"
python3 -I -c 'import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); assert "metadata.json" in z.namelist()' "$tmp/ext.zip" || die "the download is not a valid extension"
chmod 644 "$tmp/ext.zip"
as_user gnome-extensions install --force "$tmp/ext.zip" || die "gnome-extensions install failed"
dir="$TABPRO_HOME/.local/share/gnome-shell/extensions/$uuid"
if grep -lq 'Clutter\.get_default_backend' "$dir"/*.js 2>/dev/null; then
    [ -d "$SD/gjsosk-original" ] || cp -a "$dir" "$SD/gjsosk-original"
    sed -i 's/Clutter\.get_default_backend()/(global.stage.context?.get_backend() ?? Clutter.get_default_backend?.())/g' "$dir"/*.js
    log "applied the compatibility patch (original saved in $SD/gjsosk-original)"
fi
python3 -I - "$dir/metadata.json" "$major" <<'PY'
import json, sys
p, major = sys.argv[1], sys.argv[2]
with open(p) as fh:
    d = json.load(fh)
v = d.setdefault("shell-version", [])
if major not in v:
    v.append(major)
    with open(p, "w") as fh:
        json.dump(d, fh, indent=2)
    print("  added GNOME %s to the extension's supported versions" % major)
PY
chown -R "$TABPRO_USER" "$SD" "$dir" 2>/dev/null || true
cur=$(gs_get org.gnome.shell enabled-extensions)
case "$cur" in *"$uuid"*) ;; *)
    new=$(python3 -I -c 'import ast,sys; l=ast.literal_eval(sys.argv[1].replace("@as ","")); l.append(sys.argv[2]); print(l)' "$cur" "$uuid")
    gs_set org.gnome.shell enabled-extensions "$new" ;;
esac
as_user gnome-extensions enable "$uuid" 2>/dev/null || true
log "done. LOG OUT and back in so GNOME Shell loads the keyboard."
