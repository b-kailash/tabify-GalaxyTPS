#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
[ "$(findmnt -no FSTYPE /)" = btrfs ] || die "the root filesystem is not Btrfs; no snapshot taken"
have btrfs || pkg_install btrfs-progs
dev=$(findmnt -no SOURCE / | sed 's/\[.*//')
sub=$(findmnt -no FSROOT /)
[ "$sub" != "/" ] || die "the system lives in the top-level Btrfs volume; cannot snapshot it safely"
name="root-tabpro-wizard-$(date +%Y%m%d-%H%M%S)"
log "snapshotting subvolume $sub on $dev as $name"
if [ "$DRY" = 1 ]; then log "[preview] would create a read-only snapshot named $name"; exit 0; fi
mnt=$(mktemp -d); trap 'umount "$mnt" 2>/dev/null; rmdir "$mnt" 2>/dev/null' EXIT
mount -o subvolid=5 "$dev" "$mnt"
btrfs subvolume snapshot -r "$mnt$sub" "$mnt/$name" >/dev/null
mkdir -p "$SYS_STATE"; printf '%s\t%s\t%s\n' "$name" "$dev" "$sub" >> "$SYS_STATE/snapshots.list"
log "done. To roll back later, boot a rescue shell and replace the subvolume with this snapshot."
