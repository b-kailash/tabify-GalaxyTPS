#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
[ -s "$SYS_STATE/snapshots.list" ] || { log "no snapshots made by the wizard"; exit 0; }
mnt=$(mktemp -d); trap 'umount "$mnt" 2>/dev/null; rmdir "$mnt" 2>/dev/null' EXIT
while IFS=$'\t' read -r name dev _subvol; do
    [ "$DRY" = 1 ] && { log "[preview] would delete snapshot $name"; continue; }
    mountpoint -q "$mnt" || mount -o subvolid=5 "$dev" "$mnt"
    if [ -d "$mnt/$name" ]; then btrfs subvolume delete "$mnt/$name" >/dev/null && log "deleted $name"; else log "$name is already gone"; fi
done < "$SYS_STATE/snapshots.list"
[ "$DRY" = 1 ] || rm -f "$SYS_STATE/snapshots.list"
