# Shared helpers for fix scripts. Source with:  . "$TABPRO_LIB/common.sh"
# Environment provided by the tabify-GalaxyTPS frontend:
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

# ---- package manager (dnf5 on current Fedora, dnf4 on older releases) ----------
. /etc/os-release 2>/dev/null || true
FEDORA_VERSION="${VERSION_ID:-0}"
is_fedora() { [ "${ID:-}" = fedora ] || case " ${ID_LIKE:-} " in *" fedora "*) return 0 ;; *) return 1 ;; esac; }
is_atomic() { [ -e /run/ostree-booted ]; }                 # Silverblue / Kinoite: rpm-ostree, not supported
PM=""; PM_SKIP=""
if have dnf5; then PM=dnf5; PM_SKIP=--skip-unavailable; elif have dnf; then PM=dnf; PM_SKIP=--skip-broken; fi

pm_ready() {   # exit 2 (for detect scripts) when this system has no usable dnf
    [ -n "$PM" ] && ! is_atomic
}
pm_require() {
    is_atomic && die "this is an image-based Fedora (rpm-ostree); package steps are not supported here"
    [ -n "$PM" ] || die "no dnf found; install packages by hand: $*"
}
pkg_installed() { rpm -q "$1" >/dev/null 2>&1; }
pkg_install() {
    pm_require "$@"
    log "installing packages: $*"
    "$PM" install -y "$@"
}
pkg_remove() {
    pm_require "$@"
    log "removing packages: $*"
    "$PM" remove -y "$@"
}
pkg_mark_user() {   # keep a package when its dependents go away
    case "$PM" in dnf5) dnf5 mark user -y "$@" >/dev/null 2>&1 || true ;; dnf) dnf mark install "$@" >/dev/null 2>&1 || true ;; esac
}

# ---- wizard helpers ------------------------------------------------------------
# Options chosen in the wizard arrive as TABPRO_OPT_<NAME> (upper case, - becomes _).
opt()      { local v="TABPRO_OPT_$(printf %s "$1" | tr 'a-z-' 'A-Z_')"; printf '%s' "${!v-${2:-}}"; }
has_item() { case ",$1," in *",$2,"*) return 0 ;; *) return 1 ;; esac; }   # has_item "a,b,c" b
DRY="${TABPRO_DRY_RUN:-0}"
# run CMD...  executes it, or only prints it in preview mode
run() { if [ "$DRY" = 1 ]; then printf '  [preview] %s\n' "$*"; else "$@"; fi; }
SYS_STATE=/var/lib/tabify-GalaxyTPS
user_state_dir() { printf '%s/.local/state/tabify-GalaxyTPS' "${TABPRO_HOME:-$HOME}"; }

# Run a command as the user who started the wizard, with their desktop session bus.
as_user() {
    if [ "$(id -u)" -eq 0 ] && [ -n "${TABPRO_USER:-}" ] && [ "$TABPRO_USER" != root ]; then
        runuser -u "$TABPRO_USER" -- env "XDG_RUNTIME_DIR=/run/user/$TABPRO_UID" \
            "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$TABPRO_UID/bus" HOME="$TABPRO_HOME" "$@"
    else
        env "$@"
    fi
}
gs_has() { as_user gsettings list-keys "$1" 2>/dev/null | grep -qx "$2"; }   # gs_has SCHEMA KEY
gs_get() { as_user gsettings get "$1" "$2" 2>/dev/null; }
gs_set() { if [ "$DRY" = 1 ]; then printf '  [preview] gsettings set %s %s %s\n' "$1" "$2" "$3"; else as_user gsettings set "$1" "$2" "$3"; fi; }
gnome_shell_major() { gnome-shell --version 2>/dev/null | grep -o '[0-9]\+' | head -1; }

# Names of packages whose removal would hurt; used by plan_remove.
PROTECTED_RE='gnome-shell|gdm|mutter|gnome-session|gnome-settings-daemon|gnome-control-center|nautilus|NetworkManager|systemd|dbus-broker|dbus-daemon|polkit|sudo|bash|glibc|coreutils|dnf|dnf5|rpm|kernel|kernel-core|grub2-[a-z0-9-]+|shim-x64|openssh-server|firewalld|pipewire|wireplumber|xdg-desktop-portal|xdg-desktop-portal-gnome|gtk4|libadwaita|python3|fedora-release[a-z-]*'

# plan_remove PKG... : print what dnf WOULD remove (dry run). Returns 1 if that
# would take out something protected, so the caller can skip the group.
plan_remove() {
    local out names hit
    out=$("$PM" remove --assumeno "$@" 2>&1 || true)
    names=$(printf '%s\n' "$out" | sed -n -E 's/^ ([A-Za-z0-9_.+-]+) +(x86_64|noarch|i686|aarch64|armv7hl|ppc64le|s390x)( .*)?$/\1/p' | sort -u)
    printf '%s\n' "$names"
    if ! printf '%s\n' "$names" | grep -q .; then
        printf 'PROTECTED:dnf refused the removal or produced no plan\n' >&2     # an empty plan is never "safe"
        return 1
    fi
    hit=$(printf '%s\n' "$names" | grep -x -E "$PROTECTED_RE" || true)
    if [ -n "$hit" ]; then
        printf 'PROTECTED:%s\n' "$(echo $hit)" >&2
        return 1
    fi
    return 0
}

# Make a user session's D-Bus reachable (needed for gsettings / gnome-extensions
# when run over SSH or from a root helper).
user_session_env() {
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
}
