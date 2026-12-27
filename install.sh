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
MARKER=.tabify-installed
system=0 uninstall=0 prefix=""

usage() {
    cat <<'USAGE'
Usage:
  ./install.sh                 install for this user: ~/.local/share/tabify-GalaxyTPS
  sudo ./install.sh --system   install for everyone, root-owned: /usr/local/lib/tabify-GalaxyTPS (recommended)
  ./install.sh --uninstall     remove it (add --system, with sudo, for a system install)
  --prefix FOLDER              install into FOLDER instead (it must be new, empty, or an earlier install of ours)
USAGE
}

die() { echo "$*" >&2; exit 1; }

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
    [ "$(id -u)" = 0 ] || die "--system needs root: run it with sudo"
    default_app_dir=/usr/local/lib/tabify-GalaxyTPS
    bin_dir=/usr/local/bin
    apps_dir=/usr/local/share/applications
    icons_dir=/usr/local/share/icons/hicolor/scalable/apps
else
    [ "$(id -u)" != 0 ] || die "run this as your normal user (use --system with sudo for a system install)"
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    default_app_dir=$data/tabify-GalaxyTPS
    bin_dir=$HOME/.local/bin
    apps_dir=$data/applications
    icons_dir=$data/icons/hicolor/scalable/apps
fi
default_app_dir=$(realpath -m -- "$default_app_dir")
app_dir=$default_app_dir
[ -z "$prefix" ] || app_dir=$(realpath -m -- "$prefix")
launcher=$bin_dir/tabify-GalaxyTPS
desktop=$apps_dir/$APP_ID.desktop
icon=$icons_dir/$APP_ID.svg

# The launcher path goes into the desktop entry's Exec= line: keep characters out that would need escaping there.
case "$launcher" in *[\"\`\$\\\&\|%]*) die "the launcher path has a character this installer will not put in a desktop entry: $launcher" ;; esac

# ---- what may be deleted ------------------------------------------------------------------------------------
# Nothing is ever removed unless it carries our marker with this exact prefix; an install made before the marker
# existed (v0.2.0) is recognised only at the default prefix, by a list of its files. A folder that is, or holds, the
# home folder, a system folder, a git clone, or the folder running this script is never touched.
refused_prefix() {
    local d=$1 h
    h=$(realpath -m -- "$HOME")
    case "$d" in
        /|/bin|/boot|/dev|/etc|/home|/lib|/lib64|/opt|/proc|/root|/run|/sbin|/srv|/sys|/tmp|/usr|/usr/local|/var) return 0 ;;
    esac
    [ "$d" = "$h" ] && return 0
    case "$h/" in "$d"/*) return 0 ;; esac            # the prefix holds the home folder
    case "$SRC/" in "$d"/*) return 0 ;; esac          # the prefix is, or holds, the folder running this script
    [ -e "$d/.git" ] && return 0
    return 1
}

has_marker() { [ -f "$1/$MARKER" ] && [ "$(sed -n 's/^prefix=//p' "$1/$MARKER")" = "$1" ]; }

legacy_install() {
    [ "$1" = "$default_app_dir" ] || return 1
    [ "$(realpath -- "$1")" != "$SRC" ] || return 1
    [ ! -e "$1/.git" ] || return 1
    local f
    for f in tabify-GalaxyTPS lib/common.sh install.sh data/$APP_ID.svg; do [ -f "$1/$f" ] || return 1; done
}

ours() { has_marker "$1" || legacy_install "$1"; }

refresh_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$apps_dir" || true; fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then gtk-update-icon-cache -q -t "${icons_dir%/scalable/apps}" || true; fi
}

refused_prefix "$app_dir" && die "refusing to use $app_dir: it is the home folder, a system folder, a git clone, or holds this installer"

if [ "$uninstall" = 1 ]; then
    if [ -L "$launcher" ]; then
        case "$(readlink -- "$launcher")" in "$app_dir"/*) rm -f -- "$launcher" ;; *) echo "left $launcher alone: it does not point into $app_dir" >&2 ;; esac
    fi
    rm -f -- "$desktop" "$icon"
    if [ -d "$app_dir" ]; then
        if ours "$app_dir"; then
            rm -rf -- "$app_dir"
        else
            echo "left $app_dir alone: it was not installed by this installer (no $MARKER there). To remove it yourself: rm -rf '$app_dir'" >&2
        fi
    fi
    refresh_caches
    echo "Removed tabify-GalaxyTPS (the wizard's saved progress in ~/.local/state/tabify-GalaxyTPS is kept)."
    exit 0
fi

[ -f "$SRC/tabify-GalaxyTPS" ] && [ -f "$SRC/lib/common.sh" ] || die "run install.sh from inside the unpacked tabify-GalaxyTPS folder"

if [ -e "$app_dir" ] && [ -n "$(ls -A "$app_dir")" ] && ! ours "$app_dir"; then
    die "$app_dir exists and was not installed by this installer; pick another folder with --prefix"
fi

if ! python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' >/dev/null 2>&1; then
    echo "note: the window needs GTK 4 and libadwaita for Python: sudo dnf install python3-gobject gtk4 libadwaita" >&2
    echo "      (the text wizard works without them)" >&2
fi

# Copy to a new folder beside the target, then swap: a failed copy leaves an earlier install working.
parent=$(dirname -- "$app_dir")
mkdir -p -- "$parent"
new=$(mktemp -d "$parent/.tabify-new.XXXXXX")
old=""
cleanup() {
    rm -rf -- "$new"
    # interrupted between the two moves: put the earlier install back
    if [ -n "$old" ] && [ -d "$old" ] && [ ! -e "$app_dir" ]; then mv -- "$old" "$app_dir"; fi
    if [ -n "$old" ] && [ -d "$old" ]; then echo "note: the earlier install was left in $old; delete it when you no longer need it" >&2; fi
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
cp -a "$SRC/." "$new/"
rm -rf -- "$new/.git"                               # a clone is installed without its history
rm -f "$new/install.sh.bak"
version=dev
[ ! -f "$new/VERSION" ] || version=$(head -n1 "$new/VERSION")
printf 'prefix=%s\nversion=%s\n' "$app_dir" "$version" > "$new/$MARKER"
chmod -R go-w "$new"
chmod 0755 "$new"
[ "$system" = 0 ] || chown -R root:root "$new"

if [ -e "$app_dir" ]; then
    if [ -z "$(ls -A "$app_dir")" ]; then
        rmdir -- "$app_dir"
    else
        old=$(mktemp -u "$parent/.tabify-old.XXXXXX")
        mv -- "$app_dir" "$old"
    fi
fi
if ! mv -- "$new" "$app_dir"; then
    [ -z "$old" ] || mv -- "$old" "$app_dir"
    die "could not move the new install into $app_dir"
fi
[ -z "$old" ] || rm -rf -- "$old"

mkdir -p "$bin_dir" "$apps_dir" "$icons_dir"
ln -sf "$app_dir/tabify-GalaxyTPS" "$launcher"
install -m 0644 "$app_dir/data/$APP_ID.svg" "$icon"
sed "s|@EXEC@|\"$launcher\"|" "$app_dir/data/$APP_ID.desktop.in" > "$desktop"
chmod 0644 "$desktop"
refresh_caches

echo "Installed to $app_dir"
echo "  command : $launcher"
echo "  app grid: Galaxy TabPro S setup"
case ":$PATH:" in *":$bin_dir:"*) ;; *) echo "  note: $bin_dir is not on your PATH yet; log out and in, or run $launcher" ;; esac
