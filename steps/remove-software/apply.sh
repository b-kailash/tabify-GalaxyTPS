#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
sel=$(opt groups "vm,installer,crash,storage,gpufw")
rec="$SYS_STATE/removed-packages.txt"

# Package names (exact) or ^regex entries per group. Names absent from this system are ignored.
group_pkgs() {
    case "$1" in
        vm)        echo "VirtualBox-guest-additions virtualbox-guest-additions open-vm-tools open-vm-tools-desktop qemu-guest-agent spice-vdagent spice-webdavd hyperv-daemons hypervkvpd hypervvssd hypervfcopyd" ;;
        installer) echo "^anaconda.* livesys-scripts" ;;
        crash)     echo "^abrt.* ^libreport.* gnome-abrt" ;;
        storage)   echo "iscsi-initiator-utils stratisd stratis-cli mcelog" ;;
        gpufw)     echo "nvidia-gpu-firmware amd-gpu-firmware" ;;
        software)  echo "gnome-software gnome-software-rpm-ostree" ;;
        remote)    echo "gnome-remote-desktop" ;;
        typing)    echo "ibus-typing-booster" ;;
        media)     echo "rhythmbox rygel totem decibels" ;;
        gnomeapps) echo "gnome-weather gnome-clocks gnome-calendar gnome-contacts yelp malcontent-control gnome-tour" ;;
        oldviewers) echo "evince hplip-gui" ;;
    esac
}
installed_matching() {      # words or ^regexes -> installed package names (never fails)
    local all w; all=$(rpm -qa --qf '%{NAME}\n' | sort -u)
    for w in $1; do
        case "$w" in ^*) printf '%s\n' "$all" | grep -E "$w\$" || true ;; *) printf '%s\n' "$all" | grep -x -- "$w" || true ;; esac
    done | sort -u || true
}

err=$(mktemp); trap 'rm -f "$err"' EXIT
# Candidates per group, and all of them together.
cands=""; declare -A gcand
for g in $(echo "$sel" | tr ',' ' '); do
    c=$(installed_matching "$(group_pkgs "$g")")
    if [ -z "$c" ]; then log "[$g] nothing installed from this group"; continue; fi
    gcand[$g]="$c"; cands="$cands"$'\n'"$c"
done
all_pkgs=$(printf '%s\n' $cands | sort -u | tr '\n' ' ')

all_plan=""
if [ -z "${all_pkgs// /}" ]; then
    log "nothing to remove"
else
    # 1. Plan the whole selection ONCE. If it is safe, that plan is exactly what will be removed and recorded.
    log "checking the whole selection with one dry run: $(echo $all_pkgs)"
    if all_plan=$(plan_remove $all_pkgs 2>"$err"); then
        log "OK, would remove $(printf '%s\n' "$all_plan" | grep -c .) package(s) in total"
    else
        # 2. Blocked: find out which groups are responsible, skip them, and plan the survivors together.
        warn "the combined removal is blocked ($(sed -n 's/^PROTECTED://p' "$err" | head -1)); checking group by group"
        all_pkgs=""
        for g in "${!gcand[@]}"; do
            if plan_remove ${gcand[$g]} >/dev/null 2>"$err"; then
                log "[$g] OK"; all_pkgs="$all_pkgs ${gcand[$g]}"
            else
                warn "[$g] SKIPPED: removing it would also remove protected software ($(sed -n 's/^PROTECTED://p' "$err"))"
            fi
        done
        all_pkgs=$(printf '%s\n' $all_pkgs | sort -u | tr '\n' ' ')
        all_plan=""
        if [ -n "${all_pkgs// /}" ]; then
            all_plan=$(plan_remove $all_pkgs 2>"$err") || die "the remaining groups together would take out protected software ($(sed -n 's/^PROTECTED://p' "$err")); nothing was removed. Choose fewer groups."
        fi
    fi
fi

if [ -z "${all_pkgs// /}" ] || [ -z "$all_plan" ]; then
    log "nothing to remove"
else
    # keep a few handy tools that other removals may otherwise drag out as unused dependencies
    for k in smartmontools nm-connection-editor tmux; do pkg_installed "$k" && pkg_mark_user "$k"; done
    log "removing: $all_pkgs"
    if [ "$DRY" = 1 ]; then log "[preview] full plan:"; printf '%s\n' "$all_plan" | sort -u | grep . | sed 's/^/      /'
    else
        ensure_state
        printf '%s\n' "$all_plan" | sort -u | grep . >> "$rec"; sort -u -o "$rec" "$rec"
        pkg_remove $all_pkgs
    fi
fi
if [ "$(opt flatpak_unused yes)" = yes ] && have flatpak; then
    run flatpak uninstall --unused --assumeyes 2>&1 | tail -2
fi
log "done"
