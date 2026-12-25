#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
sel=$(opt games gnome-sudoku,gnome-mahjongg)
want=()
for g in $(echo "$sel" | tr ',' ' '); do
    if pkg_installed "$g"; then log "$g is already installed"; else want+=("$g"); fi
done
if [ "${#want[@]}" -eq 0 ]; then log "nothing to install"; log "done"; exit 0; fi
ensure_state
# One transaction for all games; a game missing on this release is skipped, not fatal.
run "$PM" install -y $PM_SKIP "${want[@]}" || warn "the package manager reported a problem (see above)"
if [ "$DRY" != 1 ]; then
    for g in "${want[@]}"; do
        if pkg_installed "$g"; then log "installed $g"; echo "$g" >> "$SYS_STATE/games.installed"
        else warn "$g is not available on this Fedora release; skipped"; fi
    done
fi
log "done"
