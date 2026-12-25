#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
f="$SYS_STATE/repos.installed"
[ -s "$f" ] || { log "the wizard added no repositories here; nothing to undo"; exit 0; }
for p in rpmfusion-nonfree-release rpmfusion-free-release; do
    if grep -qx "$p" "$f" && pkg_installed "$p"; then pkg_remove "$p"; fi
done
if grep -qx flathub "$f"; then
    if flatpak list --app --columns=origin 2>/dev/null | grep -qx flathub; then
        warn "Flathub apps are installed; keeping the Flathub remote"
    else
        run flatpak remote-delete --force flathub 2>/dev/null || true
    fi
fi
[ "$DRY" = 1 ] || rm -f "$f"
log "done"
