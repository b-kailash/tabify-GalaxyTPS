#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root
. "$TABPRO_FIX_DIR/lib.sh"
has_qca6174 || die "no Qualcomm QCA6174 (168c:003e) Wi-Fi chip found; nothing to do"
have curl || pkg_install curl
have sha256sum || die "sha256sum is missing"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
log "downloading the firmware from the pinned upstream commit"
for f in $ATH_FILES; do
    curl -fsSL --retry 3 -o "$tmp/$f" "$UPSTREAM_URL/$f" || die "download of $f failed; nothing was changed"
done
log "verifying checksums"
( cd "$tmp" && sha256sum -c "$TABPRO_FIX_DIR/files.sha256" ) || die "checksum mismatch; nothing was changed"

mkdir -p "$ATH_DIR"
for f in $ATH_FILES; do
    if matches_expected "$ATH_DIR/$f"; then
        log "$f is already the expected version"      # e.g. installed by hand earlier; nothing to back up
        continue
    fi
    mkdir -p "$ATH_BACKUP"
    if [ -e "$ATH_DIR/$f" ] && [ ! -e "$ATH_BACKUP/$f" ]; then
        cp -a "$ATH_DIR/$f" "$ATH_BACKUP/$f"; log "backed up existing $f"
    fi
    install -m0644 "$tmp/$f" "$ATH_DIR/$f"
    log "installed $ATH_DIR/$f"
done
log "done. Nothing else in /lib/firmware was touched. The firmware is read at next boot."
