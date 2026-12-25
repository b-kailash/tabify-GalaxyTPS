#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; is_fedora || die "this step is for Fedora"
rf=$(opt rpmfusion both); fh=$(opt flathub yes)
rel=$(rpm -E %fedora)
# Collect everything to install, then run ONE transaction.
urls=(); names=()
if [ "$rf" != none ]; then
    if ! pkg_installed rpmfusion-free-release; then
        urls+=("https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$rel.noarch.rpm"); names+=(rpmfusion-free-release)
    fi
    if [ "$rf" = both ] && ! pkg_installed rpmfusion-nonfree-release; then
        urls+=("https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-$rel.noarch.rpm"); names+=(rpmfusion-nonfree-release)
    fi
fi
if [ "$fh" = yes ] && ! have flatpak; then urls+=(flatpak); fi
ensure_state
if [ "${#urls[@]}" -gt 0 ]; then
    pkg_install "${urls[@]}"
    # remember what the wizard added, so Revert never removes what was already there
    [ "$DRY" = 1 ] || { for n in "${names[@]}"; do echo "$n" >> "$SYS_STATE/repos.installed"; done; }
fi
if [ "$fh" = yes ]; then
    if have flatpak && ! flatpak remotes --columns=name 2>/dev/null | grep -qx flathub; then
        [ "$DRY" = 1 ] || echo "flathub" >> "$SYS_STATE/repos.installed"
    fi
    run flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
fi
log "done"
