# shellcheck shell=bash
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
# shellcheck disable=SC2034  # read by the step scripts that source this file
FEDORA_VERSION="${VERSION_ID:-0}"
is_fedora() { [ "${ID:-}" = fedora ] || case " ${ID_LIKE:-} " in *" fedora "*) return 0 ;; *) return 1 ;; esac; }
is_atomic() { [ -e /run/ostree-booted ]; }                 # Silverblue / Kinoite: rpm-ostree, not supported
PM=""; PM_SKIP=""
# shellcheck disable=SC2034  # PM_SKIP is read by the step scripts
if have dnf5; then PM=dnf5; PM_SKIP=--skip-unavailable; elif have dnf; then PM=dnf; PM_SKIP=--skip-broken; fi

pm_ready() {   # exit 2 (for detect scripts) when this system has no usable dnf
    [ -n "$PM" ] && ! is_atomic
}
pm_require() {
    is_atomic && die "this is an image-based Fedora (rpm-ostree); package steps are not supported here"
    [ -n "$PM" ] || die "no dnf found; install packages by hand: $*"
}
pkg_installed() { rpm -q "$1" >/dev/null 2>&1; }
# These three honour preview mode (DRY=1): they print what they would do and change nothing.
pkg_install() {
    pm_require "$@"
    if [ "${TABPRO_DRY_RUN:-0}" = 1 ]; then printf '  [preview] %s install -y %s\n' "$PM" "$*"; return 0; fi
    log "installing packages: $*"
    "$PM" install -y "$@"
}
pkg_remove() {
    pm_require "$@"
    if [ "${TABPRO_DRY_RUN:-0}" = 1 ]; then printf '  [preview] %s remove -y %s\n' "$PM" "$*"; return 0; fi
    log "removing packages: $*"
    "$PM" remove -y "$@"
}
pkg_mark_user() {   # keep a package when its dependents go away
    [ "${TABPRO_DRY_RUN:-0}" = 1 ] && return 0
    case "$PM" in dnf5) dnf5 mark user -y "$@" >/dev/null 2>&1 || true ;; dnf) dnf mark install "$@" >/dev/null 2>&1 || true ;; esac
}

# ---- wizard helpers ------------------------------------------------------------
# Options chosen in the wizard arrive as TABPRO_OPT_<NAME> (upper case, - becomes _).
opt()      { local v; v="TABPRO_OPT_$(printf %s "$1" | tr 'a-z-' 'A-Z_')"; printf '%s' "${!v-${2:-}}"; }
has_item() { case ",$1," in *",$2,"*) return 0 ;; *) return 1 ;; esac; }   # has_item "a,b,c" b
DRY="${TABPRO_DRY_RUN:-0}"
# run CMD...  executes it, or only prints it in preview mode
run() { if [ "$DRY" = 1 ]; then printf '  [preview] %s\n' "$*"; else "$@"; fi; }
SYS_STATE="${TABPRO_STATE_DIR:-/var/lib/tabify-GalaxyTPS}"   # the override exists for tests
ensure_state() { [ "$DRY" = 1 ] || mkdir -p "$SYS_STATE"; }   # never creates anything in preview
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

# Packages whose removal would hurt. Matched against the WHOLE package name (grep -x -E).
# Families are matched by prefix so that subpackages are covered too (NetworkManager-wifi,
# systemd-udev, glibc-common, kernel-modules-core, ...). dbus and polkit are exact names only: their
# *-libs packages are also pulled in by ordinary apps and would block harmless removals.
PROTECTED_FAMILIES='gnome-shell|gdm|mutter|gnome-session|gnome-settings-daemon|gnome-control-center|nautilus|NetworkManager|systemd|glibc|kernel|grub2|shim|pipewire|wireplumber|xdg-desktop-portal|fedora-release|fedora-logos|openssh|firewalld|dnf|dnf5|libdnf|libdnf5|python3-dnf|python3-libdnf5|python3-rpm|rpm'
PROTECTED_EXACT='sudo|bash|coreutils|gtk4|libadwaita|python3|dbus|dbus-broker|dbus-daemon|polkit'
PROTECTED_RE="(${PROTECTED_FAMILIES})(-.*)?|${PROTECTED_EXACT}"

# plan_remove PKG... : print the packages dnf WOULD remove (a dry run). Return codes:
#   0  safe
#   1  the plan would remove protected software        (stderr: PROTECTED:names)
#   2  dnf cannot do it on its own: something installed needs the package, there is no plan,
#      or dnf timed out                                  (stderr: REFUSED:reason)
# Anything that cannot be classified is a 2, so an unclear result never adds a package to a removal.
PLAN_TIMEOUT="${TABPRO_PLAN_TIMEOUT:-20}"
plan_remove() {
    local out rc=0 names hit
    out=$(LC_ALL=C timeout "$PLAN_TIMEOUT" "$PM" remove --assumeno "$@" 2>&1) || rc=$?
    if [ "$rc" -eq 124 ]; then
        printf 'REFUSED:dnf took longer than %ss\n' "$PLAN_TIMEOUT" >&2
        return 2
    fi
    names=$(printf '%s\n' "$out" | sed -n -E 's/^ ([A-Za-z0-9_.+-]+) +(x86_64|noarch|i686|aarch64|armv7hl|ppc64le|s390x)( .*)?$/\1/p' | sort -u)
    if ! printf '%s\n' "$names" | grep -q .; then
        if printf '%s\n' "$out" | grep -qiE 'problem with installed package|none of the providers|^Error:|^Problem'; then
            printf 'REFUSED:something installed needs it\n' >&2
        else
            printf 'REFUSED:dnf produced no plan\n' >&2                 # an empty plan is never "safe"
        fi
        return 2
    fi
    printf '%s\n' "$names"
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
