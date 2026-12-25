#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
sel=$(opt groups "vm,installer,crash,storage,gpufw")
mkdir -p "$SYS_STATE"; rec="$SYS_STATE/removed-packages.txt"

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

all_pkgs=""; all_plan=""
for g in $(echo "$sel" | tr ',' ' '); do
    cand=$(installed_matching "$(group_pkgs "$g")")
    if [ -z "$cand" ]; then log "[$g] nothing installed from this group"; continue; fi
    log "[$g] checking: $(echo $cand)"
    if plan=$(plan_remove $cand 2>/tmp/tabpro-plan.err); then
        n=$(printf '%s\n' "$plan" | grep -c .)
        log "[$g] OK, would remove $n package(s)"
        all_pkgs="$all_pkgs $cand"; all_plan="$all_plan"$'\n'"$plan"
    else
        warn "[$g] SKIPPED: removing it would also remove protected software ($(sed -n 's/^PROTECTED://p' /tmp/tabpro-plan.err))"
    fi
done
rm -f /tmp/tabpro-plan.err
all_pkgs=$(printf '%s\n' $all_pkgs | sort -u | tr '\n' ' ')
if [ -z "${all_pkgs// /}" ]; then log "nothing to remove"
else
    # keep a few handy tools that other removals may otherwise drag out as unused dependencies
    for k in smartmontools nm-connection-editor tmux; do pkg_installed "$k" && [ "$DRY" != 1 ] && pkg_mark_user "$k"; done
    log "re-checking the combined list before removing"
    if ! plan_remove $all_pkgs >/dev/null 2>/tmp/tabpro-plan.err; then
        rm -f /tmp/tabpro-plan.err; die "the combined removal would take out protected software; nothing was removed. Choose fewer groups."
    fi
    rm -f /tmp/tabpro-plan.err
    log "removing: $all_pkgs"
    if [ "$DRY" = 1 ]; then log "[preview] full plan:"; printf '%s\n' "$all_plan" | sort -u | grep . | sed 's/^/      /'
    else
        printf '%s\n' "$all_plan" | sort -u | grep . >> "$rec"; sort -u -o "$rec" "$rec"
        "$PM" remove -y $all_pkgs
    fi
fi
if [ "$(opt flatpak_unused yes)" = yes ] && have flatpak; then
    run flatpak uninstall --unused --assumeyes 2>&1 | tail -2
fi
log "done"
