# Shared helpers for fix scripts. Source with:  . "$TABPRO_LIB/common.sh"
# Environment provided by the tabpro-fixes frontend:
#   TABPRO_FIX_DIR  directory of the fix being run
#   TABPRO_LIB      directory holding this file
#   TABPRO_USER / TABPRO_UID / TABPRO_HOME   the (non-root) user who started it
set -euo pipefail

log()  { printf '  %s\n' "$*"; }
warn() { printf '  WARNING: %s\n' "$*" >&2; }
die()  { printf '  ERROR: %s\n' "$*" >&2; exit 1; }

need_root() { [ "$(id -u)" -eq 0 ] || die "this step must run as root"; }
have()      { command -v "$1" >/dev/null 2>&1; }

# True on a Samsung Galaxy TabPro S (non-LTE or LTE).
is_tabpro_s() {
    [ "$(cat /sys/class/dmi/id/sys_vendor 2>/dev/null)" = "SAMSUNG ELECTRONICS CO., LTD." ] &&
    case "$(cat /sys/class/dmi/id/product_name 2>/dev/null)" in
        "Galaxy TabPro S"|"Galaxy TabPro S LTE") return 0 ;;
        *) return 1 ;;
    esac
}

# Install packages with dnf5 (Fedora). Only called when something is missing.
pkg_install() {
    have dnf5 || die "dnf5 not found; install manually: $*"
    log "installing packages: $*"
    dnf5 install -y "$@"
}

# Make a user session's D-Bus reachable (needed for gsettings / gnome-extensions
# when run over SSH or from a root helper).
user_session_env() {
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
}
