#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
have grubby || die "grubby is not installed; cannot edit boot entries"
log "removing nosmt from every boot entry and from the GRUB defaults"
[ "$DRY" = 1 ] && exit 0
mkdir -p "$SYS_STATE"
[ -e "$SYS_STATE/grub.default.orig" ] || cp -a /etc/default/grub "$SYS_STATE/grub.default.orig"
sed -i '/^GRUB_CMDLINE_LINUX=/ s/ *nosmt//' /etc/default/grub
grubby --update-kernel=ALL --remove-args=nosmt
date +%F > "$SYS_STATE/smt.removed"
log "done. The CPU will use all threads after the next reboot."
