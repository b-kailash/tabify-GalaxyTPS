#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
sel=$(opt groups "vm,installer,crash,storage,gpufw")
rec="$SYS_STATE/removed-packages.txt"
PROBE_LIMIT=12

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
in_set() { case " $2 " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }   # in_set WORD "a b c"

finish() {
    if [ "$(opt flatpak_unused yes)" = yes ] && have flatpak; then
        run flatpak uninstall --unused --assumeyes 2>&1 | tail -2
    fi
    log "done"
}
err=$(mktemp); trap 'rm -f "$err"' EXIT
plan_rc=0; plan_out=""; plan_msg=""
plan_set() {   # plan_set PKG... : fills plan_rc (0 safe, 1 protected, 2 refused), plan_out (the plan), plan_msg (the reason)
    plan_rc=0; plan_out=$(plan_remove "$@" 2>"$err") || plan_rc=$?
    plan_msg=$(sed -n 's/^\(PROTECTED\|REFUSED\)://p' "$err" | head -1)
}

# Candidates per group, and all of them together.
declare -A gcand; cands=""
for g in $(echo "$sel" | tr ',' ' '); do
    c=$(installed_matching "$(group_pkgs "$g")")
    if [ -z "$c" ]; then log "[$g] nothing installed from this group"; continue; fi
    gcand[$g]=$(echo $c); cands="$cands $c"
done
all_pkgs=$(printf '%s\n' $cands | sort -u | tr '\n' ' '); all_pkgs=${all_pkgs% }

final_pkgs=""; final_plan=""

by_group() {   # by_group "SET": plan each group on its own (only members of SET), skip unsafe ones, plan the survivors together
    local g c m ok=""
    for g in "${!gcand[@]}"; do
        c=""; for m in ${gcand[$g]}; do in_set "$m" "$1" && c="$c $m"; done
        [ -n "${c# }" ] || continue
        plan_set $c
        case $plan_rc in
            0) log "[$g] OK"; ok="$ok $c" ;;
            1) warn "[$g] SKIPPED: removing it would also remove protected software ($plan_msg)" ;;
            *) warn "[$g] SKIPPED: dnf cannot remove it on its own ($plan_msg)" ;;
        esac
    done
    ok=$(printf '%s\n' $ok | sort -u | tr '\n' ' '); ok=${ok% }
    [ -n "$ok" ] || return 0
    plan_set $ok
    [ "$plan_rc" -eq 0 ] || die "the remaining groups together cannot be removed safely ($plan_msg); nothing was removed. Choose fewer groups."
    final_pkgs=$ok; final_plan=$plan_out
}

if [ -z "$all_pkgs" ]; then
    log "nothing to remove"; finish; exit 0
fi

# 1. Plan the whole selection ONCE. If it is safe, that plan is exactly what is removed and recorded.
log "checking the whole selection with one dry run: $all_pkgs"
plan_set $all_pkgs
if [ "$plan_rc" -eq 0 ]; then
    final_pkgs=$all_pkgs; final_plan=$plan_out
elif [ "$plan_rc" -eq 1 ]; then
    # 2a. It would take out protected software: find out which groups are responsible.
    warn "the combined removal is blocked ($plan_msg); checking group by group"
    by_group "$all_pkgs"
else
    # 2b. dnf refuses (something installed needs one of the packages): probe one at a time, bounded.
    warn "dnf cannot remove the whole selection ($plan_msg); checking each package (at most $PROBE_LIMIT)"
    kept=""; probes=0
    for p in $all_pkgs; do
        if [ "$probes" -ge "$PROBE_LIMIT" ]; then warn "  $p left out: probe limit reached"; continue; fi
        probes=$((probes + 1))
        plan_set "$p"
        case $plan_rc in
            0) kept="$kept $p" ;;
            1) warn "  $p left out: it would remove protected software ($plan_msg)" ;;
            *) warn "  $p left out: dnf cannot remove it on its own ($plan_msg)" ;;
        esac
    done
    kept=${kept# }
    if [ -n "$kept" ]; then
        # Dropping packages changes the dependency closure: plan the rest again and check it the same way.
        plan_set $kept
        if [ "$plan_rc" -eq 0 ]; then final_pkgs=$kept; final_plan=$plan_out
        elif [ "$plan_rc" -eq 1 ]; then warn "the remaining packages would remove protected software ($plan_msg); checking group by group"; by_group "$kept"
        else warn "the remaining packages cannot be removed together ($plan_msg); removing nothing"
        fi
    fi
fi

if [ -z "$final_pkgs" ]; then
    log "nothing can be removed safely"
else
    # keep a few handy tools that other removals may otherwise drag out as unused dependencies
    for k in smartmontools nm-connection-editor tmux; do pkg_installed "$k" && pkg_mark_user "$k"; done
    log "removing: $final_pkgs"
    log "the plan ($(printf '%s\n' "$final_plan" | grep -c .) package(s) in total):"
    printf '%s\n' "$final_plan" | sort -u | grep . | sed 's/^/      /'
    if [ "$DRY" != 1 ]; then
        ensure_state
        printf '%s\n' "$final_plan" | sort -u | grep . >> "$rec"; sort -u -o "$rec" "$rec"
        pkg_remove $final_pkgs
    fi
fi
finish
