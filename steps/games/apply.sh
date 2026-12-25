#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
sel=$(opt games gnome-sudoku,gnome-mahjongg); mkdir -p "$SYS_STATE"
for g in $(echo "$sel" | tr ',' ' '); do
    if pkg_installed "$g"; then log "$g is already installed"; continue; fi
    if [ "$DRY" = 1 ]; then log "[preview] would install $g"; continue; fi
    if "$PM" install -y "$g" >/dev/null 2>&1; then log "installed $g"; echo "$g" >> "$SYS_STATE/games.installed"
    else warn "$g is not available on this Fedora release; skipped"; fi
done
log "done"
