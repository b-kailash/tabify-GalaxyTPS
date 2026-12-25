#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
have grubby || die "grubby is not installed"
[ "$DRY" = 1 ] && { log "[preview] would add nosmt back to all boot entries and to the GRUB defaults"; exit 0; }
# Edit only the nosmt argument: restoring a saved copy of /etc/default/grub would drop any later change to that file.
if grep -q '^GRUB_CMDLINE_LINUX=' /etc/default/grub && ! grep -E '^GRUB_CMDLINE_LINUX=' /etc/default/grub | grep -qw nosmt; then
    sed -i -E '/^GRUB_CMDLINE_LINUX=/ s/"$/ nosmt"/' /etc/default/grub
fi
grubby --update-kernel=ALL --args=nosmt
rm -f "$SYS_STATE/smt.removed"
log "nosmt is back (takes effect at next boot)"
