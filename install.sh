#!/usr/bin/env bash
# Installs tabify-GalaxyTPS from the folder this script is in: a launcher on the PATH, an entry in the app grid
# and an icon. Nothing runs as root unless you pass --system.
#
#   ./install.sh                 for this user: ~/.local/share/tabify-GalaxyTPS
#   sudo ./install.sh --system   for everyone, root-owned: /usr/local/lib/tabify-GalaxyTPS (recommended)
#   ./install.sh --uninstall     (add --system with sudo for a system install)
#
# Why --system is recommended: steps run as root through pkexec/sudo. In a per-user install those scripts sit in
# a folder your own account can write to, so anything running as you could change what the next root step does.
set -euo pipefail

APP_ID=io.github.tabify_GalaxyTPS
SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
system=0 uninstall=0 prefix=""

usage() { sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        --system) system=1 ;;
        --uninstall) uninstall=1 ;;
        --prefix) shift; prefix="${1:-}"; [ -n "$prefix" ] || { echo "--prefix needs a folder" >&2; exit 2; } ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

if [ "$system" = 1 ]; then
    [ "$(id -u)" = 0 ] || { echo "--system needs root: run it with sudo" >&2; exit 1; }
    app_dir=${prefix:-/usr/local/lib/tabify-GalaxyTPS}
    bin_dir=/usr/local/bin
    apps_dir=/usr/local/share/applications
    icons_dir=/usr/local/share/icons/hicolor/scalable/apps
else
    [ "$(id -u)" != 0 ] || { echo "run this as your normal user (use --system with sudo for a system install)" >&2; exit 1; }
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    app_dir=${prefix:-$data/tabify-GalaxyTPS}
    bin_dir=$HOME/.local/bin
    apps_dir=$data/applications
    icons_dir=$data/icons/hicolor/scalable/apps
fi
launcher=$bin_dir/tabify-GalaxyTPS
desktop=$apps_dir/$APP_ID.desktop
icon=$icons_dir/$APP_ID.svg

# Only ever delete a folder that is recognisably ours.
is_ours() { [ -f "$1/tabify-GalaxyTPS" ] && [ -f "$1/lib/common.sh" ]; }

refresh_caches() {
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps_dir" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "${icons_dir%/scalable/apps}" 2>/dev/null || true
}

if [ "$uninstall" = 1 ]; then
    [ -L "$launcher" ] && rm -f "$launcher"
    rm -f "$desktop" "$icon"
    if [ -d "$app_dir" ]; then
        if is_ours "$app_dir"; then rm -rf "$app_dir"; else echo "left $app_dir alone: it is not a tabify-GalaxyTPS folder" >&2; fi
    fi
    refresh_caches
    echo "Removed tabify-GalaxyTPS (the wizard's saved progress in ~/.local/state/tabify-GalaxyTPS is kept)."
    exit 0
fi

is_ours "$SRC" || { echo "run install.sh from inside the unpacked tabify-GalaxyTPS folder" >&2; exit 1; }
[ "$SRC" != "$(mkdir -p "$app_dir" && cd "$app_dir" && pwd -P)" ] || { echo "the install folder is the folder you are installing from" >&2; exit 1; }

if ! python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' >/dev/null 2>&1; then
    echo "note: the window needs GTK 4 and libadwaita for Python: sudo dnf install python3-gobject gtk4 libadwaita" >&2
    echo "      (the text wizard works without them)" >&2
fi

# Replace an earlier install of ours, never anything else.
if [ -n "$(ls -A "$app_dir" 2>/dev/null)" ]; then
    is_ours "$app_dir" || { echo "$app_dir exists and is not a tabify-GalaxyTPS folder; pick another with --prefix" >&2; exit 1; }
    rm -rf "${app_dir:?}"/* "${app_dir:?}"/.[!.]* 2>/dev/null || true
fi
cp -a "$SRC/." "$app_dir/"
rm -f "$app_dir/install.sh.bak"
chmod -R go-w "$app_dir"
[ "$system" = 1 ] && chown -R root:root "$app_dir"

mkdir -p "$bin_dir" "$apps_dir" "$icons_dir"
ln -sf "$app_dir/tabify-GalaxyTPS" "$launcher"
install -m 0644 "$app_dir/data/$APP_ID.svg" "$icon"
sed "s|@EXEC@|$launcher|" "$app_dir/data/$APP_ID.desktop.in" > "$desktop"
chmod 0644 "$desktop"
refresh_caches

echo "Installed to $app_dir"
echo "  command : $launcher"
echo "  app grid: Galaxy TabPro S setup"
case ":$PATH:" in *":$bin_dir:"*) ;; *) echo "  note: $bin_dir is not on your PATH yet; log out and in, or run $launcher" ;; esac
