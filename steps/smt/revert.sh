#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
have grubby || die "grubby is not installed"
[ "$DRY" = 1 ] && { log "[preview] would add nosmt back to all boot entries"; exit 0; }
[ -f "$SYS_STATE/grub.default.orig" ] && cp -a "$SYS_STATE/grub.default.orig" /etc/default/grub
grubby --update-kernel=ALL --args=nosmt
rm -f "$SYS_STATE/smt.removed"
log "nosmt is back (takes effect at next boot)"
