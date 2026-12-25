#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
for p in rpmfusion-nonfree-release rpmfusion-free-release; do pkg_installed "$p" && run "$PM" remove -y "$p"; done
if flatpak list --app --columns=origin 2>/dev/null | grep -qx flathub; then
    warn "Flathub apps are installed; keeping the Flathub remote"
else
    run flatpak remote-delete --force flathub 2>/dev/null || true
fi
log "done"
