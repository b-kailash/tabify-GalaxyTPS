#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; is_fedora || die "this step is for Fedora"
rf=$(opt rpmfusion both); fh=$(opt flathub yes)
rel=$(rpm -E %fedora)
if [ "$rf" != none ]; then
    pkg_installed rpmfusion-free-release || run "$PM" install -y "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$rel.noarch.rpm"
    if [ "$rf" = both ]; then
        pkg_installed rpmfusion-nonfree-release || run "$PM" install -y "https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-$rel.noarch.rpm"
    fi
fi
if [ "$fh" = yes ]; then
    have flatpak || run "$PM" install -y flatpak
    run flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
fi
log "done"
